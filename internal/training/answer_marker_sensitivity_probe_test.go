package training

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

type answerMarkerProbeModel struct {
	Name string `json:"name"`
	Path string `json:"path"`
	SHA  string `json:"sha256"`
}

type answerMarkerProbeCase struct {
	ID       string             `json:"id"`
	Question string             `json:"question"`
	Gold     string             `json:"gold"`
	PromptID string             `json:"prompt_token_sha256"`
	Classes  map[string]float64 `json:"class_logits"`
	Argmax   string             `json:"class_argmax"`
	FullTop  []answerMarkerTop  `json:"full_vocab_top5"`
}

type answerMarkerTop struct {
	ID    int     `json:"token_id"`
	Text  string  `json:"text"`
	Logit float64 `json:"logit"`
}

func answerMarkerProbePromptSHA(ids []int) string {
	h := sha256.New()
	var word [8]byte
	for _, id := range ids {
		binary.LittleEndian.PutUint64(word[:], uint64(id))
		_, _ = h.Write(word[:])
	}
	return hex.EncodeToString(h.Sum(nil))
}

func answerMarkerProbeOne(t *testing.T, m *model.GPT, tok *tokenizer.Tokenizer, persona data.Persona, question, gold string) answerMarkerProbeCase {
	t.Helper()
	prompt, err := data.ChatPrompt(tok, persona, nil, question, m.Config.Context-16)
	if err != nil {
		t.Fatal(err)
	}
	marker, err := tok.Encode("答案：")
	if err != nil {
		t.Fatal(err)
	}
	prompt = append(prompt, marker...)
	state := model.NewDecoder(m)
	var logits []float64
	for _, id := range prompt {
		logits, err = state.Next(id)
		if err != nil {
			t.Fatal(err)
		}
	}
	classIDs := make(map[string]int, 3)
	for label, char := range map[string]string{"是": "是", "否": "否", "未知": "无"} {
		ids, encodeErr := tok.Encode(char)
		if encodeErr != nil || len(ids) != 1 {
			t.Fatalf("expected one direct token for class %q: ids=%v err=%v", label, ids, encodeErr)
		}
		classIDs[label] = ids[0]
	}
	classLogits := make(map[string]float64, 3)
	classArgmax := ""
	for _, label := range []string{"是", "否", "未知"} {
		value := logits[classIDs[label]]
		classLogits[label] = value
		if classArgmax == "" || value > classLogits[classArgmax] {
			classArgmax = label
		}
	}
	order := make([]int, len(logits))
	for i := range order {
		order[i] = i
	}
	for i := 0; i < 5; i++ {
		best := i
		for j := i + 1; j < len(order); j++ {
			if logits[order[j]] > logits[order[best]] {
				best = j
			}
		}
		order[i], order[best] = order[best], order[i]
	}
	top := make([]answerMarkerTop, 0, 5)
	for _, id := range order[:min(5, len(order))] {
		text, decodeErr := tok.DecodeStrict([]int{id})
		if decodeErr != nil {
			text = fmt.Sprintf("<id:%d>", id)
		}
		top = append(top, answerMarkerTop{ID: id, Text: text, Logit: logits[id]})
	}
	return answerMarkerProbeCase{Question: question, Gold: gold, PromptID: answerMarkerProbePromptSHA(prompt), Classes: classLogits, Argmax: classArgmax, FullTop: top}
}

// This is a bounded read-only probe: it measures whether answer-token logits
// change with the fact/query direction after the same direct-answer marker.
// It does not train, generate, restrict, or repair runtime answers.
func TestAnswerMarkerSensitivityProbe乙丁(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	type checkpoint struct{ name, path, sha string }
	models := []checkpoint{
		{"start", "out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json", "c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198"},
		{"control", "out/reasoning-expansion/rename-consistency-ab-v1/control-lambda0.json", "3e66088f2672da5831b35bcaea8681b4ca0413c16977f186d588f5838a5a8a71"},
		{"treatment", "out/reasoning-expansion/rename-consistency-ab-v1/treatment-lambda0.1.json", "e4c43e1eeb1f3f3ec9abed266ef05bc84534ffde90a071e2c1abd3e48accb9b8"},
	}
	type relationCase struct{ id, question, gold string }
	cases := []relationCase{
		{"fact-BT-query-BT", "请根据已知信息回答。乙球比丁球大。乙球比丁球大吗？", "是"},
		{"fact-BT-query-TB", "请根据已知信息回答。乙球比丁球大。丁球比乙球大吗？", "否"},
		{"fact-TB-query-BT", "请根据已知信息回答。丁球比乙球大。乙球比丁球大吗？", "否"},
		{"fact-TB-query-TB", "请根据已知信息回答。丁球比乙球大。丁球比乙球大吗？", "是"},
	}
	personaPath := "data/reasoning-single-fact-semantic/v2/persona.json"
	personaBytes, err := os.ReadFile(personaPath)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.ParsePersona(personaBytes)
	if err != nil {
		t.Fatal(err)
	}
	personaSHA := sha256.Sum256(personaBytes)
	caseRows := make([]map[string]any, 0, len(cases))
	for _, c := range cases {
		caseRows = append(caseRows, map[string]any{"id": c.id, "question": c.question, "gold": c.gold})
	}
	report := map[string]any{
		"schema":         "answer-marker-sensitivity-乙丁-v1",
		"method":         "For each frozen checkpoint, run the exact direct chat prompt, teacher-force the shared 答案： marker, then record full-vocabulary top-5 and 是/否/无 class logits. No training or generated answer is involved.",
		"persona_sha256": hex.EncodeToString(personaSHA[:]),
		"cases":          caseRows,
		"models":         map[string]any{},
		"limitations":    []string{"This is a four-case, already-public diagnostic, not a generalization score.", "A teacher-forced answer marker isolates the decision position but is not free-generation accuracy.", "The probe shows sensitivity or insensitivity, not the unique internal cause."},
	}
	for _, spec := range models {
		raw, readErr := os.ReadFile(spec.path)
		if readErr != nil {
			t.Fatal(readErr)
		}
		sha := sha256.Sum256(raw)
		if got := hex.EncodeToString(sha[:]); got != spec.sha {
			t.Fatalf("%s checkpoint SHA mismatch: got %s want %s", spec.name, got, spec.sha)
		}
		m, tok, loadErr := LoadCheckpointBytes(raw)
		if loadErr != nil {
			t.Fatal(loadErr)
		}
		if tok.Size() != m.Config.VocabSize {
			t.Fatalf("%s tokenizer/model vocab mismatch", spec.name)
		}
		results := make([]answerMarkerProbeCase, 0, len(cases))
		for _, c := range cases {
			result := answerMarkerProbeOne(t, m, tok, persona, c.question, c.gold)
			result.ID = c.id
			results = append(results, result)
		}
		report["models"].(map[string]any)[spec.name] = map[string]any{
			"checkpoint": answerMarkerProbeModel{Name: spec.name, Path: spec.path, SHA: spec.sha}, "cases": results,
		}
	}
	raw, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", filepath.Join("answer-marker-sensitivity-乙丁-v1", "report.json"))
	if err := os.MkdirAll(filepath.Dir(output), 0o755); err != nil {
		t.Fatal(err)
	}
	file, err := os.OpenFile(output, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := file.Write(append(raw, '\n')); err != nil {
		_ = file.Close()
		t.Fatal(err)
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
	for modelName, rawModel := range report["models"].(map[string]any) {
		modelRows := rawModel.(map[string]any)["cases"].([]answerMarkerProbeCase)
		for _, c := range modelRows {
			otherMax := math.Inf(-1)
			for label, value := range c.Classes {
				if label != c.Gold && value > otherMax {
					otherMax = value
				}
			}
			margin := c.Classes[c.Gold] - otherMax
			t.Logf("model=%s case=%s gold=%s class_argmax=%s gold_margin=%.6f class_logits=%v full_top=%v", modelName, c.ID, c.Gold, c.Argmax, margin, c.Classes, c.FullTop)
		}
	}
	t.Logf("wrote %s", output)
}
