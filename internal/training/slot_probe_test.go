package training

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const (
	slotProbeSlots    = 4
	slotProbeClasses  = 8
	slotProbeLambda   = 0.1
	slotProbeMaxError = 1e-8
	slotProbeNullSeed = 43
)

func slotProbeSquare(size int) [][]float64 {
	a := make([][]float64, size)
	for i := range a {
		a[i] = make([]float64, size)
	}
	return a
}

func slotProbeCholesky(a [][]float64) ([][]float64, error) {
	if len(a) == 0 {
		return nil, fmt.Errorf("empty Cholesky autograd.Matrix")
	}
	scale := 0.0
	for i, row := range a {
		if len(row) != len(a) {
			return nil, fmt.Errorf("non-square Cholesky autograd.Matrix")
		}
		for _, value := range row {
			if !autograd.Finite(value) {
				return nil, fmt.Errorf("non-finite Cholesky autograd.Matrix")
			}
		}
		scale = math.Max(scale, math.Abs(row[i]))
	}
	l := slotProbeSquare(len(a))
	tolerance := 1e-12 * scale
	for i := range a {
		for j := 0; j <= i; j++ {
			if math.Abs(a[i][j]-a[j][i]) > tolerance {
				return nil, fmt.Errorf("non-symmetric Cholesky autograd.Matrix")
			}
			v := a[i][j]
			for k := 0; k < j; k++ {
				v -= l[i][k] * l[j][k]
			}
			if !autograd.Finite(v) {
				return nil, fmt.Errorf("non-finite Cholesky entry")
			}
			if j == i {
				if v <= tolerance {
					return nil, fmt.Errorf("autograd.Matrix is singular or numerically rank-deficient at pivot %d", i)
				}
				l[i][j] = math.Sqrt(v)
			} else {
				l[i][j] = v / l[j][j]
			}
		}
	}
	return l, nil
}

func slotProbeSolve(factor [][]float64, b []float64) ([]float64, error) {
	if len(factor) == 0 || len(b) != len(factor) {
		return nil, fmt.Errorf("invalid Cholesky rhs dimension")
	}
	x := make([]float64, len(b))
	for i, v := range b {
		for j := 0; j < i; j++ {
			v -= factor[i][j] * x[j]
		}
		x[i] = v / factor[i][i]
	}
	for i := len(x) - 1; i >= 0; i-- {
		v := x[i]
		for j := i + 1; j < len(x); j++ {
			v -= factor[j][i] * x[j]
		}
		x[i] = v / factor[i][i]
		if !autograd.Finite(x[i]) {
			return nil, fmt.Errorf("non-finite Cholesky solution")
		}
	}
	return x, nil
}

type slotProbeHead struct {
	weights [][]float64
	factor  [][]float64
}

func slotProbeFactorHead(weights [][]float64) (*slotProbeHead, error) {
	if len(weights) == 0 || len(weights[0]) < len(weights) {
		return nil, fmt.Errorf("head cannot have full row rank with this shape")
	}
	for _, row := range weights {
		if len(row) != len(weights[0]) {
			return nil, fmt.Errorf("ragged head autograd.Matrix")
		}
		for _, v := range row {
			if !autograd.Finite(v) {
				return nil, fmt.Errorf("non-finite head weight")
			}
		}
	}
	gram := slotProbeSquare(len(weights))
	for i, row := range weights {
		for j := 0; j <= i; j++ {
			for k, value := range row {
				gram[i][j] += value * weights[j][k]
			}
			gram[j][i] = gram[i][j]
		}
	}
	factor, err := slotProbeCholesky(gram)
	if err != nil {
		return nil, err
	}
	return &slotProbeHead{weights: weights, factor: factor}, nil
}

func (head *slotProbeHead) recover(logits []float64) ([]float64, float64, error) {
	if len(logits) != len(head.weights[0]) {
		return nil, 0, fmt.Errorf("head/logit dimensions differ")
	}
	for _, v := range logits {
		if !autograd.Finite(v) {
			return nil, 0, fmt.Errorf("non-finite native logit")
		}
	}
	b := make([]float64, len(head.weights))
	for i, row := range head.weights {
		for j, v := range row {
			b[i] += v * logits[j]
		}
	}
	h, err := slotProbeSolve(head.factor, b)
	if err != nil {
		return nil, 0, err
	}
	maxError := 0.0
	for j, observed := range logits {
		reconstructed := 0.0
		for i, value := range h {
			reconstructed += value * head.weights[i][j]
		}
		if !autograd.Finite(reconstructed) {
			return nil, 0, fmt.Errorf("non-finite reconstructed logit")
		}
		maxError = math.Max(maxError, math.Abs(reconstructed-observed))
	}
	if maxError > slotProbeMaxError {
		return nil, maxError, fmt.Errorf("full-logit reconstruction error %g exceeds %g", maxError, slotProbeMaxError)
	}
	return h, maxError, nil
}

type slotProbeExample struct {
	hidden []float64
	labels [slotProbeSlots]int
}

type slotProbeStdSummary struct {
	Min         float64  `json:"min"`
	MinPositive *float64 `json:"min_positive"`
	Max         float64  `json:"max"`
	Mean        float64  `json:"mean"`
	ZeroCount   int      `json:"zero_count"`
}

type slotProbeReadout struct {
	mean, std []float64
	coeffs    [slotProbeSlots * slotProbeClasses][]float64
	rawStd    slotProbeStdSummary
}

func (readout *slotProbeReadout) standardize(hidden []float64) ([]float64, error) {
	if len(hidden) != len(readout.mean) {
		return nil, fmt.Errorf("unexpected hidden dimension")
	}
	x := make([]float64, len(hidden)+1)
	for j, value := range hidden {
		x[j] = (value - readout.mean[j]) / readout.std[j]
		if !autograd.Finite(x[j]) {
			return nil, fmt.Errorf("non-finite standardized feature")
		}
	}
	x[len(hidden)] = 1
	return x, nil
}

func slotProbeFit(train []slotProbeExample) (*slotProbeReadout, error) {
	if len(train) == 0 || len(train[0].hidden) == 0 {
		return nil, fmt.Errorf("empty probe training set")
	}
	dim := len(train[0].hidden)
	readout := &slotProbeReadout{mean: make([]float64, dim), std: make([]float64, dim)}
	for i, example := range train {
		if len(example.hidden) != dim {
			return nil, fmt.Errorf("inconsistent training feature width")
		}
		for j, value := range example.hidden {
			if !autograd.Finite(value) {
				return nil, fmt.Errorf("non-finite training feature")
			}
			readout.mean[j] += (value - readout.mean[j]) / float64(i+1)
		}
	}
	for _, example := range train {
		for j, value := range example.hidden {
			delta := value - readout.mean[j]
			readout.std[j] += delta * delta / float64(len(train))
		}
	}
	readout.rawStd.Min = math.Inf(1)
	minPositive := math.Inf(1)
	for j := range readout.std {
		readout.std[j] = math.Sqrt(readout.std[j])
		if !autograd.Finite(readout.mean[j]) || !autograd.Finite(readout.std[j]) {
			return nil, fmt.Errorf("non-finite feature statistics")
		}
		std := readout.std[j]
		readout.rawStd.Min = math.Min(readout.rawStd.Min, std)
		readout.rawStd.Max = math.Max(readout.rawStd.Max, std)
		readout.rawStd.Mean += std
		if std == 0 {
			readout.rawStd.ZeroCount++
			readout.std[j] = 1
		} else {
			minPositive = math.Min(minPositive, std)
		}
	}
	readout.rawStd.Mean /= float64(dim)
	if autograd.Finite(minPositive) {
		readout.rawStd.MinPositive = &minPositive
	}
	gram := slotProbeSquare(dim + 1)
	rhs := [slotProbeSlots * slotProbeClasses][]float64{}
	for i := range rhs {
		rhs[i] = make([]float64, dim+1)
	}
	for _, example := range train {
		x, err := readout.standardize(example.hidden)
		if err != nil {
			return nil, err
		}
		for i, v := range x {
			for j := 0; j <= i; j++ {
				gram[i][j] += v * x[j]
			}
		}
		for slot, label := range example.labels {
			if label < 0 || label >= slotProbeClasses {
				return nil, fmt.Errorf("slot label outside the fixed object inventory")
			}
			target := rhs[slot*slotProbeClasses+label]
			for j, v := range x {
				target[j] += v
			}
		}
	}
	for i := range gram {
		for j := 0; j < i; j++ {
			gram[j][i] = gram[i][j]
		}
		if i < dim {
			gram[i][i] += slotProbeLambda
		}
	}
	factor, err := slotProbeCholesky(gram)
	if err != nil {
		return nil, err
	}
	for i, target := range rhs {
		readout.coeffs[i], err = slotProbeSolve(factor, target)
		if err != nil {
			return nil, err
		}
	}
	return readout, nil
}

func (readout *slotProbeReadout) predict(hidden []float64) ([slotProbeSlots]int, error) {
	var predictions [slotProbeSlots]int
	x, err := readout.standardize(hidden)
	if err != nil {
		return predictions, err
	}
	for slot := range predictions {
		best := math.Inf(-1)
		for label := range slotProbeClasses {
			score := 0.0
			for j, weight := range readout.coeffs[slot*slotProbeClasses+label] {
				score += weight * x[j]
			}
			if !autograd.Finite(score) {
				return predictions, fmt.Errorf("non-finite readout score")
			}
			if score > best {
				predictions[slot], best = label, score
			}
		}
	}
	return predictions, nil
}

const (
	slotProbeMarker        = "答案："
	slotProbeOutput        = "out/reasoning-expansion/slot-probe-v1.json"
	slotProbeSourceRoot    = "data/reasoning-cohort-balance/v1/"
	slotProbeVocabularySHA = "8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58"
)

var (
	slotProbeObjectNames = [slotProbeClasses]string{"甲球", "乙球", "丙球", "丁球", "戊球", "己球", "庚球", "辛球"}
	slotProbeSlotNames   = [slotProbeSlots]string{"fact_left", "fact_right", "query_left", "query_right"}
	slotProbeNativeNames = [3]string{"是", "否", "无"}
	slotProbeNativeGold  = [3]string{"是", "否", "无法确定"}
)

type slotProbeFile struct {
	Path   string `json:"path"`
	SHA256 string `json:"sha256"`
}

type slotProbeSourceRow struct {
	ID           string         `json:"id"`
	Task         string         `json:"task"`
	Split        string         `json:"split"`
	Format       string         `json:"answer_format"`
	Question     string         `json:"question"`
	Answer       string         `json:"answer"`
	Constraint   int            `json:"constraint_count"`
	Facts        []string       `json:"facts"`
	Rules        []string       `json:"rules"`
	FactScene    string         `json:"fact_scene"`
	QuerySubject string         `json:"query_subject"`
	QueryObject  string         `json:"query_object"`
	QueryNegated bool           `json:"question_negated"`
	Messages     []data.Message `json:"messages"`
}

type slotProbeCase struct {
	id, question string
	idHash       [sha256.Size]byte
	labels       [slotProbeSlots]int
	nativeGold   int
}

type slotProbeLoadedModel struct {
	file  slotProbeFile
	model *model.GPT
	tok   *tokenizer.Tokenizer
}

func slotProbePinnedBytes(file slotProbeFile) ([]byte, error) {
	data, err := os.ReadFile(file.Path)
	if err != nil {
		return nil, err
	}
	if digest := fmt.Sprintf("%x", sha256.Sum256(data)); digest != file.SHA256 {
		return nil, fmt.Errorf("%s SHA256 = %s, expected %s", file.Path, digest, file.SHA256)
	}
	return data, nil
}

func slotProbeLoadCases(raw []byte, split string, expectedRows, expectedWorlds int, seenIDs, seenQuestions map[string]bool, worldSplits map[[2]int]string) ([]slotProbeCase, error) {
	result := make([]slotProbeCase, 0, expectedRows)
	worlds := map[[2]int]bool{}
	for i, line := range bytes.Split(bytes.TrimSuffix(raw, []byte("\n")), []byte("\n")) {
		var row slotProbeSourceRow
		if err := json.Unmarshal(line, &row); err != nil {
			return nil, fmt.Errorf("%s row %d: %w", split, i+1, err)
		}
		if row.ID == "" || row.Question == "" || seenIDs[row.ID] || seenQuestions[row.Question] ||
			row.Split != split || row.Task != "size" || row.Format != "direct" || row.Constraint != 1 ||
			row.QueryNegated || len(row.Facts) != 1 || len(row.Rules) != 0 {
			return nil, fmt.Errorf("%s row %d has unexpected or duplicate source geometry", split, i+1)
		}
		var scene []json.RawMessage
		var task string
		var edges [][]string
		if err := json.Unmarshal([]byte(row.FactScene), &scene); err != nil || len(scene) != 2 ||
			json.Unmarshal(scene[0], &task) != nil || task != "size" ||
			json.Unmarshal(scene[1], &edges) != nil || len(edges) != 1 || len(edges[0]) != 2 {
			return nil, fmt.Errorf("%s row %s has invalid single-fact scene", split, row.ID)
		}
		names := [slotProbeSlots]string{edges[0][0], edges[0][1], row.QuerySubject, row.QueryObject}
		c := slotProbeCase{id: row.ID, question: row.Question, idHash: sha256.Sum256([]byte(row.ID))}
		for slot, object := range names {
			c.labels[slot] = slices.Index(slotProbeObjectNames[:], object)
			if c.labels[slot] < 0 {
				return nil, fmt.Errorf("%s row %s has unregistered object %q", split, row.ID, object)
			}
		}
		if c.labels[0] == c.labels[1] || c.labels[2] == c.labels[3] {
			return nil, fmt.Errorf("%s row %s has a self-comparison", split, row.ID)
		}
		statement := names[0] + "比" + names[1] + "大。"
		expectedQuestion := "请根据已知信息回答。" + statement + names[2] + "比" + names[3] + "大吗？"
		c.nativeGold = slices.Index(slotProbeNativeGold[:], row.Answer)
		if row.Facts[0] != statement || row.Question != expectedQuestion || c.nativeGold < 0 ||
			len(row.Messages) != 2 || row.Messages[0] != (data.Message{Role: "user", Content: row.Question}) ||
			row.Messages[1] != (data.Message{Role: "assistant", Content: slotProbeMarker + row.Answer + "。"}) {
			return nil, fmt.Errorf("%s row %s has inconsistent fact, query, or message metadata", split, row.ID)
		}
		world := [2]int{min(c.labels[0], c.labels[1]), max(c.labels[0], c.labels[1])}
		if other := worldSplits[world]; other != "" && other != split {
			return nil, fmt.Errorf("fact-object pair overlaps %s and %s", other, split)
		}
		worldSplits[world] = split
		worlds[[2]int{c.labels[0], c.labels[1]}] = true
		seenIDs[row.ID], seenQuestions[row.Question] = true, true
		result = append(result, c)
	}
	if len(result) != expectedRows || len(worlds) != expectedWorlds {
		return nil, fmt.Errorf("%s has %d rows and %d directed fact worlds, expected %d and %d",
			split, len(result), len(worlds), expectedRows, expectedWorlds)
	}
	return result, nil
}

func slotProbeLoadModel(file slotProbeFile) (slotProbeLoadedModel, error) {
	raw, err := slotProbePinnedBytes(file)
	if err != nil {
		return slotProbeLoadedModel{}, err
	}
	m, tok, err := LoadCheckpointBytes(raw)
	if err != nil {
		return slotProbeLoadedModel{}, err
	}
	expected := model.Config{VocabSize: 649, Context: 4096, Dim: 64, Heads: 4, Layers: 3, Fused: true}
	vocabDigest := fmt.Sprintf("%x", sha256.Sum256([]byte(string(tok.Chars))))
	if m.Config != expected || tok.ByteFallback || tok.Size() != expected.VocabSize ||
		vocabDigest != slotProbeVocabularySHA {
		return slotProbeLoadedModel{}, fmt.Errorf("%s has unexpected config or ordered vocabulary", file.Path)
	}
	return slotProbeLoadedModel{file: file, model: m, tok: tok}, nil
}

func slotProbePrefix(tok *tokenizer.Tokenizer, p data.Persona, question string, context int) ([]int, error) {
	common, err := tok.Encode(slotProbeMarker)
	if err != nil {
		return nil, err
	}
	prefix, err := data.ChatPrompt(tok, p, nil, question, context-len(common))
	if err != nil {
		return nil, err
	}
	prefix = append(prefix, common...)
	expected := p.Prefix() + "问：" + question + "\n答：" + slotProbeMarker
	decoded, err := tok.DecodeStrict(prefix)
	if err != nil || decoded != expected {
		return nil, fmt.Errorf("prompt and common marker do not match checkpoint vocabulary")
	}
	return prefix, nil
}

type slotProbeNativeRow struct {
	ID            string     `json:"id"`
	Logits        [3]float64 `json:"class_token_logits"`
	Probabilities [3]float64 `json:"probabilities_conditional_on_three_class_tokens"`
	Predicted     string     `json:"predicted_class_token"`
	Gold          string     `json:"gold_class_token"`
}

type slotProbeFeatures struct {
	examples               []slotProbeExample
	nativeRows             []slotProbeNativeRow
	maxReconstructionError float64
}

func slotProbeExtract(m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, head *slotProbeHead, classIDs [3]int, cases []slotProbeCase) (slotProbeFeatures, error) {
	split := slotProbeFeatures{
		examples:   make([]slotProbeExample, 0, len(cases)),
		nativeRows: make([]slotProbeNativeRow, 0, len(cases)),
	}
	for _, c := range cases {
		prefix, err := slotProbePrefix(tok, p, c.question, m.Config.Context)
		if err != nil {
			return split, fmt.Errorf("case %s: %w", c.id, err)
		}
		decoder := model.NewDecoder(m)
		var logits []float64
		for _, id := range prefix {
			logits, err = decoder.Next(id)
			if err != nil {
				return split, fmt.Errorf("case %s: %w", c.id, err)
			}
		}
		hidden, maxError, err := head.recover(logits)
		if err != nil {
			return split, fmt.Errorf("case %s: %w", c.id, err)
		}
		split.maxReconstructionError = math.Max(split.maxReconstructionError, maxError)
		split.examples = append(split.examples, slotProbeExample{hidden: hidden, labels: c.labels})
		row := slotProbeNativeRow{ID: c.id, Gold: slotProbeNativeNames[c.nativeGold]}
		best := 0
		for i, id := range classIDs {
			row.Logits[i] = logits[id]
			if row.Logits[i] > row.Logits[best] {
				best = i
			}
		}
		var total float64
		for i, logit := range row.Logits {
			row.Probabilities[i] = math.Exp(logit - row.Logits[best])
			total += row.Probabilities[i]
		}
		for i := range row.Probabilities {
			row.Probabilities[i] /= total
		}
		row.Predicted = slotProbeNativeNames[best]
		split.nativeRows = append(split.nativeRows, row)
	}
	return split, nil
}

type slotProbeAccuracy struct {
	Correct int `json:"correct"`
	Total   int `json:"total"`
}

type slotProbeReadoutResult struct {
	Slots    map[string]slotProbeAccuracy `json:"slots"`
	AllSlots slotProbeAccuracy            `json:"all_four_slots"`
}

type slotProbeSplitResult struct {
	slotProbeReadoutResult
	Native                 slotProbeAccuracy    `json:"native_class_token_argmax"`
	MaxReconstructionError float64              `json:"max_absolute_full_logit_reconstruction_error"`
	NativeRows             []slotProbeNativeRow `json:"native_class_token_logits_by_id"`
}

func slotProbeScoreSlots(readout *slotProbeReadout, examples []slotProbeExample) (slotProbeReadoutResult, error) {
	result := slotProbeReadoutResult{
		Slots:    make(map[string]slotProbeAccuracy, slotProbeSlots),
		AllSlots: slotProbeAccuracy{Total: len(examples)},
	}
	var counts [slotProbeSlots]int
	for _, example := range examples {
		got, err := readout.predict(example.hidden)
		if err != nil {
			return result, err
		}
		for i, value := range got {
			if value == example.labels[i] {
				counts[i]++
			}
		}
		if got == example.labels {
			result.AllSlots.Correct++
		}
	}
	for i, name := range slotProbeSlotNames {
		result.Slots[name] = slotProbeAccuracy{Correct: counts[i], Total: len(examples)}
	}
	return result, nil
}

func slotProbeScore(readout *slotProbeReadout, split slotProbeFeatures) (slotProbeSplitResult, error) {
	slots, err := slotProbeScoreSlots(readout, split.examples)
	if err != nil {
		return slotProbeSplitResult{}, err
	}
	result := slotProbeSplitResult{
		slotProbeReadoutResult: slots,
		Native:                 slotProbeAccuracy{Total: len(split.nativeRows)},
		MaxReconstructionError: split.maxReconstructionError,
		NativeRows:             split.nativeRows,
	}
	for _, row := range split.nativeRows {
		if row.Predicted == row.Gold {
			result.Native.Correct++
		}
	}
	return result, nil
}

type slotProbeMajoritySlot struct {
	ID    int               `json:"object_id"`
	Name  string            `json:"object_name"`
	Train slotProbeAccuracy `json:"train"`
	Dev   slotProbeAccuracy `json:"dev"`
}

func slotProbeMajorityBaseline(train, dev []slotProbeCase) map[string]slotProbeMajoritySlot {
	baseline := make(map[string]slotProbeMajoritySlot, slotProbeSlots)
	for slot, name := range slotProbeSlotNames {
		var counts [slotProbeClasses]int
		for _, c := range train {
			counts[c.labels[slot]]++
		}
		best := 0
		for i, count := range counts {
			if count > counts[best] {
				best = i
			}
		}
		result := slotProbeMajoritySlot{
			ID: best, Name: slotProbeObjectNames[best],
			Train: slotProbeAccuracy{Correct: counts[best], Total: len(train)},
			Dev:   slotProbeAccuracy{Total: len(dev)},
		}
		for _, c := range dev {
			if c.labels[slot] == best {
				result.Dev.Correct++
			}
		}
		baseline[name] = result
	}
	return baseline
}

func slotProbeShuffleTrainLabels(train []slotProbeExample) []slotProbeExample {
	shuffled := slices.Clone(train)
	rng := rand.New(rand.NewSource(slotProbeNullSeed))
	for i, j := range rng.Perm(len(train)) {
		shuffled[i].labels = train[j].labels
	}
	return shuffled
}

type slotProbeModelResult struct {
	Checkpoint  slotProbeFile          `json:"checkpoint"`
	Config      model.Config           `json:"config"`
	Vocabulary  string                 `json:"ordered_vocabulary_sha256"`
	ClassIDs    [3]int                 `json:"native_class_token_ids"`
	TrainRawStd slotProbeStdSummary    `json:"train_raw_feature_std"`
	Train       slotProbeSplitResult   `json:"train"`
	Dev         slotProbeSplitResult   `json:"dev"`
	ShuffledDev slotProbeReadoutResult `json:"shuffled_train_label_null_dev"`
}

func slotProbeRunModel(loaded slotProbeLoadedModel, p data.Persona, train, dev []slotProbeCase) (slotProbeModelResult, error) {
	m, tok := loaded.model, loaded.tok
	result := slotProbeModelResult{Checkpoint: loaded.file, Config: m.Config, Vocabulary: slotProbeVocabularySHA}
	if len(m.Head) != m.Config.Dim {
		return result, fmt.Errorf("unexpected head height")
	}
	weights := make([][]float64, len(m.Head))
	for i, row := range m.Head {
		if len(row) != m.Config.VocabSize {
			return result, fmt.Errorf("unexpected head width")
		}
		weights[i] = make([]float64, len(row))
		for j, v := range row {
			weights[i][j] = v.Data
		}
	}
	head, err := slotProbeFactorHead(weights)
	if err != nil {
		return result, err
	}
	for i, name := range slotProbeNativeNames {
		ids, err := tok.Encode(name)
		if err != nil || len(ids) != 1 {
			return result, fmt.Errorf("expected one native class token for %q", name)
		}
		result.ClassIDs[i] = ids[0]
	}
	trainFeatures, err := slotProbeExtract(m, tok, p, head, result.ClassIDs, train)
	if err != nil {
		return result, err
	}
	readout, err := slotProbeFit(trainFeatures.examples)
	if err != nil {
		return result, err
	}
	result.TrainRawStd = readout.rawStd
	result.Train, err = slotProbeScore(readout, trainFeatures)
	if err != nil {
		return result, err
	}
	devFeatures, err := slotProbeExtract(m, tok, p, head, result.ClassIDs, dev)
	if err != nil {
		return result, err
	}
	result.Dev, err = slotProbeScore(readout, devFeatures)
	if err != nil {
		return result, err
	}
	nullReadout, err := slotProbeFit(slotProbeShuffleTrainLabels(trainFeatures.examples))
	if err != nil {
		return result, err
	}
	result.ShuffledDev, err = slotProbeScoreSlots(nullReadout, devFeatures.examples)
	return result, err
}

func slotProbeCaseIDs(cases []slotProbeCase) []string {
	ids := make([]string, len(cases))
	for i, c := range cases {
		ids[i] = c.id
	}
	return ids
}

func slotProbeWriteReport(path string, report any) error {
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
	if err != nil {
		return err
	}
	_, writeErr := f.Write(append(data, '\n'))
	closeErr := f.Close()
	if writeErr != nil {
		return writeErr
	}
	return closeErr
}

func TestDecisionSlotLinearProbe(t *testing.T) {
	if os.Getenv("TINYGPT_SLOT_PROBE") != "1" {
		t.Skip("set TINYGPT_SLOT_PROBE=1 to run the frozen-checkpoint slot probe")
	}
	logHistoricalProbeStart(t)
	outputPath := historicalProbeOutputPath(t, "out/historical-probe-runs", slotProbeOutput)
	trainFile := slotProbeFile{slotProbeSourceRoot + "size/train.direct.jsonl", "bda411e3ad251f30f45f201c42de6f8a1c451b604bc251fea1f4f14fa091d4a4"}
	devFile := slotProbeFile{slotProbeSourceRoot + "size/dev.direct.jsonl", "d9a4d097b22623e8ed3e2345b88b06eb1843aa61bbebcf9e5026b31e43d6edd6"}
	personaFile := slotProbeFile{slotProbeSourceRoot + "persona.json", "8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888"}
	inputFiles := []slotProbeFile{
		trainFile, devFile, personaFile,
		{slotProbeSourceRoot + "manifest.json", "818ef15e862ed48244de338e48fca2beb64e203a963a2ae03df8cb5ae512c414"},
		{"scripts/prepare_cohort_balance.py", "93dddc5768036701bb38b898d23c2296d295abfd77278672a0534b6e9a3d798b"},
		{"scripts/prepare_semantic_contrast.py", "c3fdafb63f766e086617efebf0e894cb7e48ad5c460bca327012a916758234b6"},
		{"scripts/_archive/2026-11-29-go-trainer/train-reasoning-semantic-stage.ps1", "bc179aa63706a717f6cd5ce82940fb802f08758088043dacd9b3655868972e66"},
		{"inference.go", "315a730c8e249125da40f615f058764b6434e0a17230d8cf2ede1b35dd49b5d4"},
		{"gpt.go", "e23a5a58d7ed688c89e348b8fa6d8143efdcb65d7b9340069d4a8bf471f5cf98"},
		{"checkpoint.go", "f38784b1eefce244d08e24103803f19bc31ddfcc92433d1a304f0fe3b906b50d"},
		{"dialog.go", "a1630c46154f5a27feb5b6714600935d53f19108bab8bf935b3a3bb9ddb5a4f2"},
		{"tokenizer.go", "7f9f996662a0594d1daac4954caf2f1bf0604dc1127dfc13efecfb6694df80a3"},
	}
	files := make(map[string][]byte, len(inputFiles))
	for _, file := range inputFiles {
		data, err := slotProbePinnedBytes(file)
		if err != nil {
			t.Fatal(err)
		}
		files[file.Path] = data
	}
	probeSource, err := os.ReadFile("slot_probe_test.go")
	if err != nil {
		t.Fatal(err)
	}
	inputFiles = append(inputFiles, slotProbeFile{"slot_probe_test.go", fmt.Sprintf("%x", sha256.Sum256(probeSource))})
	p, err := data.ParsePersona(files[personaFile.Path])
	if err != nil {
		t.Fatal(err)
	}
	seenIDs, seenQuestions := map[string]bool{}, map[string]bool{}
	worldSplits := map[[2]int]string{}
	allTrain, err := slotProbeLoadCases(files[trainFile.Path], "train", 1600, 40, seenIDs, seenQuestions, worldSplits)
	if err != nil {
		t.Fatal(err)
	}
	dev, err := slotProbeLoadCases(files[devFile.Path], "dev", 24, 8, seenIDs, seenQuestions, worldSplits)
	if err != nil {
		t.Fatal(err)
	}
	sort.Slice(allTrain, func(i, j int) bool {
		if cmp := bytes.Compare(allTrain[i].idHash[:], allTrain[j].idHash[:]); cmp != 0 {
			return cmp < 0
		}
		return allTrain[i].id < allTrain[j].id
	})
	train := allTrain[:256]
	checkpoints := []slotProbeFile{
		{"out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json", "15ac0f199bd142dea5bc8133307482446f6837a72a532ddf2f7f7bb6d560f4eb"},
		{"out/reasoning-expansion/cohort-balance-v1/size/size-direct-s42/step001000.json", "e37e335c5f42c4342235ef9a9879fe67dcbf2f9a5f80cb0a805d7096099b9017"},
		{"out/reasoning-expansion/fresh-size-v1/size/size-direct-s42/step001000.json", "a033836b99439c9da09af5993f7fb77a40c472f6696c62029e01223c41abe870"},
	}
	models := make([]slotProbeLoadedModel, len(checkpoints))
	for i, file := range checkpoints {
		models[i], err = slotProbeLoadModel(file)
		if err != nil {
			t.Fatalf("%s: %v", file.Path, err)
		}
	}
	results := make([]slotProbeModelResult, 0, len(models))
	for _, model := range models {
		t.Logf("probing %s with %d train and %d dev cases", model.file.Path, len(train), len(dev))
		result, err := slotProbeRunModel(model, p, train, dev)
		if err != nil {
			t.Fatalf("%s: %v", model.file.Path, err)
		}
		results = append(results, result)
	}
	report := struct {
		Version           int                              `json:"version"`
		Method            string                           `json:"method"`
		Limits            []string                         `json:"limits"`
		Files             []slotProbeFile                  `json:"files"`
		TrainPopulation   int                              `json:"train_population"`
		TrainSelection    string                           `json:"train_selection"`
		TrainIDs          []string                         `json:"train_ids"`
		DevIDs            []string                         `json:"dev_ids"`
		ObjectNames       [slotProbeClasses]string         `json:"object_names_by_id"`
		SlotOrder         [slotProbeSlots]string           `json:"slot_order"`
		NativeClassOrder  [3]string                        `json:"native_class_token_order"`
		PromptSuffix      string                           `json:"prompt_suffix_after_normal_chat_prompt"`
		RidgeLambda       float64                          `json:"ridge_lambda"`
		PenalizeBias      bool                             `json:"penalize_bias"`
		MajorityBaseline  map[string]slotProbeMajoritySlot `json:"train_majority_baseline_by_slot"`
		ShuffledLabelSeed int64                            `json:"shuffled_train_label_null_seed"`
		MaxLogitError     float64                          `json:"max_allowed_absolute_logit_reconstruction_error"`
		Models            []slotProbeModelResult           `json:"models"`
	}{
		Version: 1,
		Method:  "Recover the final normalized hidden vector by solving (W W^T)h = W logits with a full-row-rank Cholesky factor. Reconstruct all 649 logits for every case. Fit four 8-class linear ridge readouts jointly via 32 one-hot targets, population mean and standard deviation from train only, and an unpenalized intercept. Constant features use scale 1. Ties resolve to the first class in the recorded order.",
		Limits: []string{
			"Supervised diagnostic readout of frozen hidden features at a supplied common answer marker. This does not measure model.GPT free generation or show what model.GPT uses to make its native decision.",
			"Low linear-readout accuracy does not establish that the information is absent from nonlinear features.",
			"Standardization rescales even tiny nonzero features. Inspect raw training feature standard deviations and logit reconstruction before interpreting the readout. The logit reconstruction error is not a bound on individual recovered hidden coordinates.",
			"Native logits and conditional probabilities compare only the first class tokens 是/否/无 at the marker. 无 represents 无法确定 and is not a generated full answer.",
			"The single shuffled-label null permutes complete train label rows only, fits the same ridge probe, and scores against true dev labels. It is a control, not a sampling distribution.",
			"Readout weights are neither persisted nor used for model changes, answering, runtime inference, or answer post-processing.",
			"Dev is the existing 24-row fold. No held-out file is read and this is not a new blind test.",
		},
		Files: inputFiles, TrainPopulation: len(allTrain),
		TrainSelection: "First 256 rows sorted ascending by SHA-256 of the UTF-8 ID, then ID for a tie. All 24 dev rows in file order.",
		TrainIDs:       slotProbeCaseIDs(train), DevIDs: slotProbeCaseIDs(dev),
		ObjectNames: slotProbeObjectNames, SlotOrder: slotProbeSlotNames, NativeClassOrder: slotProbeNativeNames,
		PromptSuffix: slotProbeMarker, RidgeLambda: slotProbeLambda, PenalizeBias: false,
		MajorityBaseline: slotProbeMajorityBaseline(train, dev), ShuffledLabelSeed: slotProbeNullSeed,
		MaxLogitError: slotProbeMaxError, Models: results,
	}
	if err := os.MkdirAll(filepath.Dir(outputPath), 0755); err != nil {
		t.Fatal(err)
	}
	if err := slotProbeWriteReport(outputPath, report); err != nil {
		t.Fatal(err)
	}
	t.Logf("wrote %s", outputPath)
}

func TestSlotProbeSyntheticHeadRecovery(t *testing.T) {
	// Forward projection of h = [2,-1] through a nonsquare full-row-rank head.
	head := [][]float64{{1, 2, 0, -1}, {0, -1, 3, 1}}
	logits := []float64{2, 5, -3, -3}
	factored, err := slotProbeFactorHead(head)
	if err != nil {
		t.Fatal(err)
	}
	hidden, maxError, err := factored.recover(logits)
	if err != nil || maxError > 1e-12 || len(hidden) != 2 ||
		math.Abs(hidden[0]-2) > 1e-12 || math.Abs(hidden[1]+1) > 1e-12 {
		t.Fatalf("recovery failed: hidden=%v error=%g err=%v", hidden, maxError, err)
	}
	if _, _, err = factored.recover([]float64{2, 5, -3, 9}); err == nil {
		t.Fatal("accepted logits outside the head row space")
	}
	if _, _, err = factored.recover([]float64{2, 5, math.NaN(), -3}); err == nil {
		t.Fatal("accepted non-finite logits")
	}
	if _, err = slotProbeFactorHead([][]float64{{1, 2, 3}, {2, 4, 6}}); err == nil {
		t.Fatal("accepted a rank-deficient head")
	}
	if _, err = slotProbeFactorHead([][]float64{{1, 2, math.Inf(1)}, {2, 4, 6}}); err == nil {
		t.Fatal("accepted a non-finite head")
	}
}

func TestSlotProbeSyntheticRidgeFourSlots(t *testing.T) {
	toy := func(labels [4]int) slotProbeExample {
		features := make([]float64, 33)
		for slot, label := range labels {
			features[8*slot+label] = float64(slot+1) * 2
		}
		features[32] = 37 // a constant feature has zero training variance
		return slotProbeExample{hidden: features, labels: labels}
	}
	var train, dev []slotProbeExample
	for i := range 8 {
		for j := range 8 {
			train = append(train, toy([4]int{i, j, (i + j) % 8, (2*i + j) % 8}))
			dev = append(dev, toy([4]int{i, j, (i + j + 1) % 8, (2*i + j + 3) % 8}))
		}
	}
	readout, err := slotProbeFit(train)
	if err != nil {
		t.Fatal(err)
	}
	for _, set := range [][]slotProbeExample{train, dev} {
		for _, example := range set {
			got, err := readout.predict(example.hidden)
			if err != nil || got != example.labels {
				t.Fatalf("predicted %v, want %v, error=%v", got, example.labels, err)
			}
		}
	}
	if readout.mean[32] != 37 || readout.std[32] != 1 {
		t.Fatalf("unexpected constant-feature scaling: %g / %g", readout.mean[32], readout.std[32])
	}
	dev[0].hidden[0] = math.Inf(-1)
	if _, err = readout.predict(dev[0].hidden); err == nil {
		t.Fatal("accepted a non-finite dev feature")
	}
	train[0].hidden[0] = math.NaN()
	if _, err = slotProbeFit(train); err == nil {
		t.Fatal("accepted a non-finite training feature")
	}
}

func TestSlotProbeSyntheticPromptAndControls(t *testing.T) {
	persona := data.Persona{Name: "小兔", City: "上海", Grade: "三年级", Father: "张三"}
	question := "甲球比乙球大吗？"
	want := persona.Prefix() + "问：" + question + "\n答：答案："
	tok := tokenizer.NewTokenizer(want)
	prefix, err := slotProbePrefix(tok, persona, question, 4096)
	if err != nil {
		t.Fatal(err)
	}
	if decoded, err := tok.DecodeStrict(prefix); err != nil || decoded != want {
		t.Fatalf("response marker prefilling changed: %q, %v", decoded, err)
	}

	train := []slotProbeCase{{labels: [4]int{1, 2, 3, 4}}, {labels: [4]int{1, 6, 3, 4}}, {labels: [4]int{2, 2, 5, 6}}}
	dev := []slotProbeCase{{labels: [4]int{2, 2, 3, 6}}, {labels: [4]int{2, 2, 5, 4}}}
	baseline := slotProbeMajorityBaseline(train, dev)
	for i, name := range slotProbeSlotNames {
		wantID := [4]int{1, 2, 3, 4}[i]
		wantDev := [4]int{0, 2, 1, 1}[i]
		if got := baseline[name]; got.ID != wantID || got.Train != (slotProbeAccuracy{2, 3}) ||
			got.Dev != (slotProbeAccuracy{wantDev, 2}) {
			t.Fatalf("wrong train-majority baseline for %s: %+v", name, got)
		}
	}

	examples := make([]slotProbeExample, 16)
	for i := range examples {
		examples[i] = slotProbeExample{hidden: []float64{float64(i)}, labels: [4]int{i % 8, i / 8, 0, 0}}
	}
	shuffled := slotProbeShuffleTrainLabels(examples)
	repeated := slotProbeShuffleTrainLabels(examples)
	seen := map[[4]int]bool{}
	changed := false
	for i, example := range shuffled {
		if !slices.Equal(example.hidden, examples[i].hidden) || example.labels != repeated[i].labels ||
			examples[i].labels != [4]int{i % 8, i / 8, 0, 0} || seen[example.labels] {
			t.Fatalf("invalid deterministic null permutation at %d", i)
		}
		seen[example.labels] = true
		changed = changed || example.labels != examples[i].labels
	}
	if !changed {
		t.Fatal("label permutation was the identity")
	}
}
