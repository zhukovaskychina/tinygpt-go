package cli

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math/rand"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/loss"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

type continuationFixture struct {
	dir, train, persona, base string
}

func newContinuationFixture(t *testing.T) continuationFixture {
	t.Helper()
	f := continuationFixture{dir: t.TempDir()}
	f.train, f.persona, f.base = f.path("train.jsonl"), f.path("persona.json"), f.path("base.json")
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "家长"}
	payload, err := json.Marshal(p)
	if err != nil {
		t.Fatal(err)
	}
	writeContinuationFile(t, f.persona, payload)
	var rows bytes.Buffer
	encoder := json.NewEncoder(&rows)
	for i, category := range []string{"z", "a", "a", "z", "a"} {
		err = encoder.Encode(dataset.DialogExample{ID: fmt.Sprint(i), Category: category, Group: fmt.Sprintf("scene-%d", i/2), Messages: []dataset.Message{
			{Role: "user", Content: "第" + fmt.Sprint(i) + "题🧩"},
			{Role: "assistant", Content: "；答案：" + fmt.Sprint(i) + "好"},
		}})
		if err != nil {
			t.Fatal(err)
		}
	}
	writeContinuationFile(t, f.train, rows.Bytes())
	legacy := tokenizer.NewTokenizer(p.Prefix() + "问：答：；答案：第题好\n�")
	tok, err := tokenizer.ProtocolTokenizer(legacy)
	if err != nil {
		t.Fatal(err)
	}
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 4, Layers: 1, Fused: true}, 5)
	if err != nil {
		t.Fatal(err)
	}
	if err = training.SaveCheckpoint(f.base, m, tok); err != nil {
		t.Fatal(err)
	}
	return f
}

func newCounterfactualPairFixture(t *testing.T) continuationFixture {
	t.Helper()
	f := newContinuationFixture(t)
	answers := []string{"是", "是", "否", "否", "无法确定"}
	categories := []string{"z", "a", "a", "z", "a"}
	var rows bytes.Buffer
	encoder := json.NewEncoder(&rows)
	for i := range answers {
		question := "事实" + fmt.Sprint(i) + "。甲球比乙球大吗？"
		if err := encoder.Encode(dataset.DialogExample{ID: fmt.Sprint(i), Category: categories[i], Question: question, Answer: answers[i], Messages: []dataset.Message{
			{Role: "user", Content: question}, {Role: "assistant", Content: "；答案：" + answers[i]},
		}}); err != nil {
			t.Fatal(err)
		}
	}
	writeContinuationFile(t, f.train, rows.Bytes())
	return f
}

func (f continuationFixture) path(name string) string { return filepath.Join(f.dir, name) }

func (f continuationFixture) args(out string, steps int, extra ...string) []string {
	return append([]string{
		"-data", f.train, "-persona", f.persona, "-init", f.base, "-tokenizer-from-init",
		"-dim", "4", "-layers", "1", "-batch", "3", "-workers", "2", "-seed", "0",
		"-lr", "0.002", "-final-answer-weight", "3", "-loss-samples", "1",
		"-save-every", "0", "-out", out, "-steps", fmt.Sprint(steps),
	}, extra...)
}

func readContinuationFile(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func writeContinuationFile(t *testing.T, path string, data []byte) {
	t.Helper()
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
}

func runContinuation(t *testing.T, args []string) {
	t.Helper()
	if err := trainChatCommand(args); err != nil {
		t.Fatal(err)
	}
}

func TestTrainChatStateExactContinuation(t *testing.T) {
	f := newContinuationFixture(t)
	full, first, resumed := f.path("full.json"), f.path("first.json"), f.path("resumed.json")
	runContinuation(t, f.args(full, 4, "-save-state", "-save-every", "3"))
	runContinuation(t, f.args(first, 2, "-save-state", "-save-every", "1"))
	runContinuation(t, f.args(resumed, 2, "-init", first, "-resume-state", first+".adam.json",
		"-save-state", "-save-every", "3", "-loss-samples", "2", "-log-every", "1"))
	for _, comparison := range [][2]string{
		{full, resumed}, {full + ".adam.json", resumed + ".adam.json"},
		{f.path("full-step000003.json"), f.path("resumed-step000003.json")},
		{f.path("full-step000003.json.adam.json"), f.path("resumed-step000003.json.adam.json")},
	} {
		if !bytes.Equal(readContinuationFile(t, comparison[0]), readContinuationFile(t, comparison[1])) {
			t.Errorf("different weights or training state for %s and %s", comparison[0], comparison[1])
		}
	}
	readContinuationFile(t, f.path("first-step000001.json.adam.json"))
	_, tok, err := training.LoadCheckpoint(resumed)
	if err != nil || !tok.ByteFallback {
		t.Fatalf("expected v2 tokenizer from resumed model, got %v", err)
	}
	restored, err := training.ReadChatTrainingState(resumed + ".adam.json")
	if err != nil {
		t.Fatal(err)
	}
	if restored.Step != 4 {
		t.Fatalf("expected global step 4, got %d", restored.Step)
	}
	groups := map[string][]int{"a": {1, 2, 4}, "z": {0, 3}}
	names := []string{"a", "z"}
	original := rand.New(rand.NewSource(0))
	legacyNext := func() int {
		group := groups[names[original.Intn(len(names))]]
		return group[original.Intn(len(group))]
	}
	for range 4 * 3 {
		legacyNext()
	}
	next := rand.New(rand.NewSource(restored.Seed))
	training.ReplayChatTrainingSamples(next, groups, names, restored.Step, restored.Batch)
	for range 3 {
		if got, want := training.SampleChatTrainingIndex(next, groups, names), legacyNext(); got != want {
			t.Fatalf("next sampled row changed: wanted %d, got %d", want, got)
		}
	}

	// A second resume exercises the sample selected immediately after the matching step 4.
	// Each row has a distinct input and supervised answer, and the batch changes between steps.
	fullNext, resumedNext := f.path("full-next.json"), f.path("resume-next.json")
	runContinuation(t, f.args(fullNext, 5, "-save-state"))
	runContinuation(t, f.args(resumedNext, 1, "-init", resumed, "-resume-state", resumed+".adam.json", "-save-state"))
	if !bytes.Equal(readContinuationFile(t, fullNext), readContinuationFile(t, resumedNext)) ||
		!bytes.Equal(readContinuationFile(t, fullNext+".adam.json"), readContinuationFile(t, resumedNext+".adam.json")) {
		t.Fatal("the next selected batch diverged")
	}

	plain := f.path("plain.json")
	runContinuation(t, f.args(plain, 4))
	if !bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, plain)) {
		t.Fatal("opting into state changed training weights")
	}
	if _, err := os.Stat(plain + ".adam.json"); !os.IsNotExist(err) {
		t.Fatalf("default training should not write state, stat result %v", err)
	}
	resumeOnly := f.path("resume-only.json")
	runContinuation(t, f.args(resumeOnly, 2, "-init", first, "-resume-state", first+".adam.json"))
	if _, err := os.Stat(resumeOnly + ".adam.json"); !os.IsNotExist(err) {
		t.Fatalf("resume should not imply saving state, stat result %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, resumeOnly)) {
		t.Fatal("resume-only weights diverged")
	}
	warmStart := f.path("warm-start.json")
	runContinuation(t, f.args(warmStart, 2, "-init", first))
	if bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, warmStart)) {
		t.Fatal("plain -init unexpectedly restored optim.Adam and sampler")
	}
}

func TestCounterfactualGroupSamplerBalancesGroupsWithinCategory(t *testing.T) {
	groups := map[string]map[string][]int{
		"a": {"large": {0, 1, 2, 3, 4, 5, 6, 7, 8}, "small": {9}},
		"b": {"b1": {10}, "b2": {11}},
	}
	groupNames := map[string][]string{"a": {"large", "small"}, "b": {"b1", "b2"}}
	rng := rand.New(rand.NewSource(7))
	counts := make([]int, 12)
	for range 40000 {
		index := training.SampleChatTrainingIndexByCounterfactualGroup(rng, groups, []string{"a", "b"}, groupNames)
		counts[index]++
	}
	categoryA, categoryB := 0, 0
	for i, count := range counts {
		if i < 10 {
			categoryA += count
		} else {
			categoryB += count
		}
	}
	if categoryA < 19700 || categoryA > 20300 || categoryB < 19700 || categoryB > 20300 {
		t.Fatalf("categories are not balanced: a=%d b=%d", categoryA, categoryB)
	}
	largeGroup, smallGroup := 0, counts[9]
	for _, count := range counts[:9] {
		largeGroup += count
	}
	if largeGroup < 9700 || largeGroup > 10300 || smallGroup < 9700 || smallGroup > 10300 {
		t.Fatalf("groups within category a are not balanced: large=%d small=%d", largeGroup, smallGroup)
	}
	for i, count := range counts[:9] {
		if count < 900 || count > 1300 {
			t.Fatalf("rows within large group are not sampled uniformly: row %d=%d", i, count)
		}
	}

	first := rand.New(rand.NewSource(19))
	continued := rand.New(rand.NewSource(19))
	for range 23 {
		training.SampleChatTrainingIndexByCounterfactualGroup(first, groups, []string{"a", "b"}, groupNames)
	}
	training.ReplayChatTrainingSamplesByCounterfactualGroup(continued, groups, []string{"a", "b"}, groupNames, 23, 1)
	if got, want := training.SampleChatTrainingIndexByCounterfactualGroup(continued, groups, []string{"a", "b"}, groupNames), training.SampleChatTrainingIndexByCounterfactualGroup(first, groups, []string{"a", "b"}, groupNames); got != want {
		t.Fatalf("group-aware sampler replay diverged: wanted %d, got %d", want, got)
	}
}

func TestDifficultyStageSamplerIsDeterministicAndUsesExpectedStage(t *testing.T) {
	rows := map[string]map[string][]int{
		"information": {"basic": {2, 3}, "two": {6, 7}, "three": {10, 11}, "variation": {14, 15}},
		"size":        {"basic": {0, 1}, "two": {4, 5}, "three": {8, 9}, "variation": {12, 13}},
	}
	categories := []string{"information", "size"}
	difficulties := []string{"basic", "two", "three", "variation"}
	first, replay := rand.New(rand.NewSource(42)), rand.New(rand.NewSource(42))
	for step := 0; step < 1000; step++ {
		wantDifficulty := difficulties[step/250]
		for sample := 0; sample < 8; sample++ {
			got := training.SampleChatTrainingIndexByDifficultyStage(first, rows, categories, difficulties, step, 1000)
			if got != training.SampleChatTrainingIndexByDifficultyStage(replay, rows, categories, difficulties, step, 1000) {
				t.Fatalf("sampler replay diverged at step %d sample %d", step, sample)
			}
			if got/4 != step/250 {
				t.Fatalf("step %d selected row %d outside difficulty %q", step, got, wantDifficulty)
			}
		}
	}
}

func TestDifficultyStageSamplerHasBalancedExpectedExposure(t *testing.T) {
	rows := map[string]map[string][]int{
		"information": {"basic": {0}, "two": {1}, "three": {2}, "variation": {3}},
		"size":        {"basic": {4}, "two": {5}, "three": {6}, "variation": {7}},
	}
	categories := []string{"information", "size"}
	difficulties := []string{"basic", "two", "three", "variation"}
	rng := rand.New(rand.NewSource(9))
	counts := make([]int, 8)
	for step := 0; step < 1000; step++ {
		for range 8 {
			counts[training.SampleChatTrainingIndexByDifficultyStage(rng, rows, categories, difficulties, step, 1000)]++
		}
	}
	for i, count := range counts {
		if count < 900 || count > 1100 {
			t.Fatalf("category/difficulty exposure %d = %d, want near 1000", i, count)
		}
	}
}

func TestDifficultyStageGroupsRejectMissingStages(t *testing.T) {
	_, _, err := training.BuildChatDifficultyGroups([]dataset.DialogExample{
		{ID: "only-basic", Category: "size", Difficulty: "basic"},
	}, training.V4DifficultyStages)
	if err == nil || !strings.Contains(err.Error(), "no examples at difficulty") {
		t.Fatalf("expected missing-stage error, got %v", err)
	}
}

func TestDifficultyMetadataDoesNotChangeModelInput(t *testing.T) {
	persona := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "家长"}
	tok := tokenizer.NewTokenizer(persona.Prefix() + "问：答：问题答案\n�")
	base := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "问题"}, {Role: "assistant", Content: "答案"}}}
	baseIDs, baseMask, err := dataset.EncodeDialog(tok, persona, base)
	if err != nil {
		t.Fatal(err)
	}
	base.Difficulty = "variation"
	withMetadataIDs, withMetadataMask, err := dataset.EncodeDialog(tok, persona, base)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(baseIDs, withMetadataIDs) || !slices.Equal(baseMask, withMetadataMask) {
		t.Fatal("difficulty metadata changed model input or supervision mask")
	}
}

func TestCounterfactualTripletSamplerSelectsAllThreeLabelsForSameQuery(t *testing.T) {
	rows := []dataset.DialogExample{
		{ID: "s-yes", Category: "size", Question: "甲球比乙球大。甲球比乙球大吗？", Answer: "是"},
		{ID: "s-no", Category: "size", Question: "乙球比甲球大。甲球比乙球大吗？", Answer: "否"},
		{ID: "s-unknown", Category: "size", Question: "甲球和乙球颜色相同。甲球比乙球大吗？", Answer: "无法确定"},
		{ID: "i-yes", Category: "information", Question: "甲兔在树下。甲兔在树下吗？", Answer: "是"},
		{ID: "i-no", Category: "information", Question: "甲兔不在树下。甲兔在树下吗？", Answer: "否"},
		{ID: "i-unknown", Category: "information", Question: "甲兔喜欢画画。甲兔在树下吗？", Answer: "无法确定"},
	}
	groups, categories, questionNames, err := training.BuildChatCounterfactualTriplets(rows)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(categories, []string{"information", "size"}) {
		t.Fatalf("categories are not deterministic: %v", categories)
	}
	first, replay := rand.New(rand.NewSource(9)), rand.New(rand.NewSource(9))
	for _, category := range categories {
		triplet := training.SampleChatCounterfactualTripletForCategory(first, groups, category, questionNames[category])
		if got := training.SampleChatCounterfactualTripletForCategory(replay, groups, category, questionNames[category]); got != triplet {
			t.Fatalf("triplet replay diverged: %v != %v", got, triplet)
		}
		labels := map[string]bool{}
		query := training.CounterfactualQueryKey(rows[triplet[0]])
		for _, index := range triplet {
			if rows[index].Category != category || training.CounterfactualQueryKey(rows[index]) != query {
				t.Fatalf("triplet mixed category or final query: %+v", triplet)
			}
			labels[rows[index].Answer] = true
		}
		if len(labels) != 3 {
			t.Fatalf("triplet omitted a label: %v", labels)
		}
	}
}

func TestCounterfactualTripletBuilderRejectsCategoryWithoutCompleteTriplet(t *testing.T) {
	rows := []dataset.DialogExample{
		{ID: "a1", Category: "size", Question: "甲球比乙球大吗？", Answer: "是"},
		{ID: "a2", Category: "size", Question: "乙球比甲球大吗？", Answer: "否"},
		{ID: "b1", Category: "information", Question: "甲兔在树下吗？", Answer: "是"},
	}
	if _, _, _, err := training.BuildChatCounterfactualTriplets(rows); err == nil {
		t.Fatal("expected an error because information has no complete three-label query")
	}
}

func TestSceneTripletSamplerKeepsAllLabelsInsideTwoFactWorlds(t *testing.T) {
	rows := []dataset.DialogExample{
		{ID: "a-yes", Category: "size", Group: "world-a", FactScene: "fact-a", Answer: "是"},
		{ID: "a-no", Category: "size", Group: "world-a", FactScene: "fact-a", Answer: "否"},
		{ID: "a-unknown-1", Category: "size", Group: "world-a", FactScene: "fact-a", Answer: "无法确定"},
		{ID: "a-unknown-2", Category: "size", Group: "world-a", FactScene: "fact-a", Answer: "无法确定"},
		{ID: "b-yes", Category: "size", Group: "world-b", FactScene: "fact-b", Answer: "是"},
		{ID: "b-no", Category: "size", Group: "world-b", FactScene: "fact-b", Answer: "否"},
		{ID: "b-unknown-1", Category: "size", Group: "world-b", FactScene: "fact-b", Answer: "无法确定"},
		{ID: "b-unknown-2", Category: "size", Group: "world-b", FactScene: "fact-b", Answer: "无法确定"},
	}
	groups, names, err := training.BuildChatSceneTriplets(rows)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(names, []string{"fact-a", "fact-b"}) {
		t.Fatalf("scene names are not stable: %v", names)
	}
	first, replay := rand.New(rand.NewSource(47)), rand.New(rand.NewSource(47))
	for sample := 0; sample < 30; sample++ {
		indices := training.SampleChatSceneTripletBatch(first, groups, names)
		if got := training.SampleChatSceneTripletBatch(replay, groups, names); got != indices {
			t.Fatalf("scene-triplet replay diverged: %v != %v", indices, got)
		}
		selectedScenes := map[string]map[string]bool{}
		for _, index := range indices {
			row := rows[index]
			if selectedScenes[row.FactScene] == nil {
				selectedScenes[row.FactScene] = map[string]bool{}
			}
			selectedScenes[row.FactScene][row.Answer] = true
		}
		if len(selectedScenes) != 2 {
			t.Fatalf("batch must contain two distinct fact worlds: %+v", indices)
		}
		for scene, labels := range selectedScenes {
			for _, label := range training.CounterfactualTripletLabels {
				if !labels[label] {
					t.Fatalf("fact world %s omitted label %q: %+v", scene, label, indices)
				}
			}
		}
	}
}

func TestSceneTripletBuilderRejectsIncompleteOrMixedWorldGroups(t *testing.T) {
	rows := []dataset.DialogExample{
		{ID: "a-yes", Category: "size", Group: "a", FactScene: "fact-a", Answer: "是"},
		{ID: "a-no", Category: "size", Group: "a", FactScene: "fact-a", Answer: "否"},
		{ID: "a-unknown", Category: "size", Group: "a", FactScene: "fact-a", Answer: "无法确定"},
		{ID: "b-yes", Category: "size", Group: "b", FactScene: "fact-b", Answer: "是"},
		{ID: "b-no", Category: "size", Group: "b", FactScene: "fact-b", Answer: "否"},
		{ID: "b-unknown", Category: "size", Group: "b", FactScene: "fact-b", Answer: "无法确定"},
	}
	if _, _, err := training.BuildChatSceneTriplets(rows[:5]); err == nil {
		t.Fatal("expected incomplete scene triplet to be rejected")
	}
	mixed := append([]dataset.DialogExample(nil), rows...)
	mixed[1].Group = "other-group"
	if _, _, err := training.BuildChatSceneTriplets(mixed); err == nil {
		t.Fatal("expected a fact scene that appears under multiple groups to be rejected")
	}
	if _, _, err := training.BuildChatSceneTriplets(rows[:3]); err == nil {
		t.Fatal("expected one-world batch source to be rejected")
	}
}

func TestBuildChatSceneTripletsForFrozenSizeTrainingFile(t *testing.T) {
	rows, err := dataset.ReadJSONL[dataset.DialogExample]("data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	groups, names, err := training.BuildChatSceneTriplets(rows)
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 1600 || len(groups) != 40 || len(names) != 40 {
		t.Fatalf("rows=%d groups=%d names=%d; expected frozen 1600-row/40-world training set", len(rows), len(groups), len(names))
	}
	for _, name := range names {
		labels := groups[name]
		if len(labels["是"]) != 1 || len(labels["否"]) != 1 || len(labels["无法确定"]) != 38 {
			t.Fatalf("unexpected label counts for fact scene %s: yes=%d no=%d unknown=%d", name, len(labels["是"]), len(labels["否"]), len(labels["无法确定"]))
		}
	}
}

func TestFrozenSameSceneSamplerExposureReplay(t *testing.T) {
	rows, err := dataset.ReadJSONL[dataset.DialogExample]("data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	controlGroups, controlCategories, _, err := loss.BuildRenameConsistencyPairs(rows)
	if err != nil {
		t.Fatal(err)
	}
	sceneGroups, sceneNames, err := training.BuildChatSceneTriplets(rows)
	if err != nil {
		t.Fatal(err)
	}
	controlCounts := map[string]int{}
	controlTrace := sha256.New()
	controlRNG := rand.New(rand.NewSource(42))
	for step := 0; step < 500; step++ {
		for pairIndex := 0; pairIndex < 4; pairIndex++ {
			pair := loss.SampleRenameConsistencyPair(controlRNG, controlGroups, controlCategories)
			controlCounts[rows[pair.Left].Answer]++
			controlCounts[rows[pair.Right].Answer]++
			fmt.Fprintf(controlTrace, "%s\t%s\n", rows[pair.Left].ID, rows[pair.Right].ID)
		}
	}
	if got := fmt.Sprintf("%x", controlTrace.Sum(nil)); got != "ad8e962d41a471a4db29a48d898ae151d0caf1f03001e24833243501bfeb656b" {
		t.Fatalf("control replay hash=%s does not match the completed run", got)
	}
	sceneCounts := map[string]int{}
	sceneTrace := sha256.New()
	sceneRNG := rand.New(rand.NewSource(42))
	for step := 0; step < 500; step++ {
		batch := training.SampleChatSceneTripletBatch(sceneRNG, sceneGroups, sceneNames)
		for _, index := range batch {
			sceneCounts[rows[index].Answer]++
			fmt.Fprintf(sceneTrace, "%s\n", rows[index].ID)
		}
	}
	if got := fmt.Sprintf("%x", sceneTrace.Sum(nil)); got != "036a34032fdfd87f91162930f0ca892b80e848bf8944d8ecc5f217b0f13cbf1c" {
		t.Fatalf("treatment replay hash=%s does not match the completed run", got)
	}
	for _, label := range training.CounterfactualTripletLabels {
		if controlCounts[label] < 1200 || controlCounts[label] > 1450 {
			t.Fatalf("control did not maintain approximately balanced label exposure: %v", controlCounts)
		}
		if sceneCounts[label] < 1200 || sceneCounts[label] > 1450 {
			t.Fatalf("treatment did not maintain approximately balanced label exposure: %v", sceneCounts)
		}
	}
	if controlCounts["是"]+controlCounts["否"]+controlCounts["无法确定"] != 4000 || sceneCounts["是"]+sceneCounts["否"]+sceneCounts["无法确定"] != 4000 {
		t.Fatalf("replay must account for 4000 rows per arm: control=%v treatment=%v", controlCounts, sceneCounts)
	}
	t.Logf("control: sampled=%v trace_sha256=%x", controlCounts, controlTrace.Sum(nil))
	t.Logf("treatment: sampled=%v trace_sha256=%x", sceneCounts, sceneTrace.Sum(nil))
	if path := os.Getenv("TINYGPT_SAME_SCENE_EXPOSURE_AUDIT_OUT"); path != "" {
		audit, err := buildFrozenSameSceneExposureAudit(rows)
		if err != nil {
			t.Fatal(err)
		}
		payload, err := json.MarshalIndent(audit, "", "  ")
		if err != nil {
			t.Fatal(err)
		}
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, append(payload, '\n'), 0o644); err != nil {
			t.Fatal(err)
		}
		t.Logf("detailed exposure audit: %s", path)
	}
}

type frozenExposureRow struct {
	ID             string `json:"id"`
	Category       string `json:"category"`
	Answer         string `json:"answer"`
	FactScene      string `json:"fact_scene"`
	QuerySubject   string `json:"query_subject"`
	QueryObject    string `json:"query_object"`
	Question       string `json:"question"`
	Counterfactual string `json:"counterfactual_group,omitempty"`
}

type frozenExposureUpdate struct {
	Step int                 `json:"step"`
	Rows []frozenExposureRow `json:"rows"`
}

type frozenExposureArm struct {
	Mode                 string                 `json:"sampling_mode"`
	TraceSHA256          string                 `json:"trace_sha256"`
	SampledRows          int                    `json:"sampled_rows"`
	IDOccurrences        map[string]int         `json:"id_occurrences"`
	AnswerCounts         map[string]int         `json:"answer_counts"`
	CategoryCounts       map[string]int         `json:"category_counts"`
	EntityOccurrences    map[string]int         `json:"entity_occurrences"`
	FactSceneOccurrences map[string]int         `json:"fact_scene_occurrences"`
	DirectedPairCounts   map[string]int         `json:"directed_pair_occurrences"`
	QueryDirectionCounts map[string]int         `json:"query_direction_counts"`
	Updates              []frozenExposureUpdate `json:"updates"`
}

func buildFrozenSameSceneExposureAudit(rows []dataset.DialogExample) (map[string]any, error) {
	controlGroups, controlCategories, _, err := loss.BuildRenameConsistencyPairs(rows)
	if err != nil {
		return nil, err
	}
	sceneGroups, sceneNames, err := training.BuildChatSceneTriplets(rows)
	if err != nil {
		return nil, err
	}
	newArm := func(mode string) *frozenExposureArm {
		return &frozenExposureArm{Mode: mode, IDOccurrences: map[string]int{}, AnswerCounts: map[string]int{}, CategoryCounts: map[string]int{}, EntityOccurrences: map[string]int{}, FactSceneOccurrences: map[string]int{}, DirectedPairCounts: map[string]int{}, QueryDirectionCounts: map[string]int{}, Updates: make([]frozenExposureUpdate, 0, 500)}
	}
	control := newArm(loss.RenameConsistencySamplingMode)
	treatment := newArm(training.SameSceneTripletSamplingMode)
	controlTrace, treatmentTrace := sha256.New(), sha256.New()
	controlRNG, treatmentRNG := rand.New(rand.NewSource(42)), rand.New(rand.NewSource(42))
	for step := 1; step <= 500; step++ {
		cu := frozenExposureUpdate{Step: step, Rows: make([]frozenExposureRow, 0, 8)}
		for range 4 {
			pair := loss.SampleRenameConsistencyPair(controlRNG, controlGroups, controlCategories)
			for _, index := range []int{pair.Left, pair.Right} {
				row := rows[index]
				cu.Rows = append(cu.Rows, auditFrozenExposureRow(control, row))
			}
			fmt.Fprintf(controlTrace, "%s\t%s\n", rows[pair.Left].ID, rows[pair.Right].ID)
		}
		control.Updates = append(control.Updates, cu)

		tu := frozenExposureUpdate{Step: step, Rows: make([]frozenExposureRow, 0, 8)}
		batch := training.SampleChatSceneTripletBatch(treatmentRNG, sceneGroups, sceneNames)
		for _, index := range batch {
			row := rows[index]
			fmt.Fprintln(treatmentTrace, row.ID)
			tu.Rows = append(tu.Rows, auditFrozenExposureRow(treatment, row))
		}
		treatment.Updates = append(treatment.Updates, tu)
	}
	control.TraceSHA256 = fmt.Sprintf("%x", controlTrace.Sum(nil))
	treatment.TraceSHA256 = fmt.Sprintf("%x", treatmentTrace.Sum(nil))
	if control.TraceSHA256 != "ad8e962d41a471a4db29a48d898ae151d0caf1f03001e24833243501bfeb656b" || treatment.TraceSHA256 != "036a34032fdfd87f91162930f0ca892b80e848bf8944d8ecc5f217b0f13cbf1c" {
		return nil, fmt.Errorf("replayed sequence hashes do not match training logs: control=%s treatment=%s", control.TraceSHA256, treatment.TraceSHA256)
	}
	return map[string]any{"schema": "same-scene-sampling-exposure-replay-v1", "source": "deterministic offline replay using frozen JSONL, sampler implementation and seed 42; validated against each training log's sequence SHA256", "seed": 42, "updates_per_arm": 500, "rows_per_update": 8, "control": control, "treatment": treatment}, nil
}

func auditFrozenExposureRow(arm *frozenExposureArm, row dataset.DialogExample) frozenExposureRow {
	arm.SampledRows++
	arm.IDOccurrences[row.ID]++
	arm.AnswerCounts[row.Answer]++
	arm.CategoryCounts[row.Category]++
	arm.FactSceneOccurrences[row.FactScene]++
	var scene []any
	if err := json.Unmarshal([]byte(row.FactScene), &scene); err == nil && len(scene) == 2 {
		var relations [][]string
		encoded, _ := json.Marshal(scene[1])
		if json.Unmarshal(encoded, &relations) == nil && len(relations) == 1 && len(relations[0]) == 2 {
			a, b := relations[0][0], relations[0][1]
			pair := a + "\x00" + b
			arm.DirectedPairCounts[pair]++
			arm.EntityOccurrences[a]++
			arm.EntityOccurrences[b]++
			direction := "other_or_missing"
			if row.QuerySubject == a && row.QueryObject == b {
				direction = "same_as_fact"
			} else if row.QuerySubject == b && row.QueryObject == a {
				direction = "reversed_from_fact"
			}
			arm.QueryDirectionCounts[direction]++
		}
	}
	return frozenExposureRow{ID: row.ID, Category: row.Category, Answer: row.Answer, FactScene: row.FactScene, QuerySubject: row.QuerySubject, QueryObject: row.QueryObject, Question: row.Question, Counterfactual: row.Group}
}

func TestTrainChatCounterfactualGroupSamplerExactResume(t *testing.T) {
	f := newContinuationFixture(t)
	full, first, resumed := f.path("group-full.json"), f.path("group-first.json"), f.path("group-resumed.json")
	runContinuation(t, f.args(full, 4, "-save-state", "-sample-counterfactual-groups"))
	runContinuation(t, f.args(first, 2, "-save-state", "-sample-counterfactual-groups"))
	runContinuation(t, f.args(resumed, 2, "-init", first, "-resume-state", first+".adam.json", "-save-state", "-sample-counterfactual-groups"))
	for _, pair := range [][2]string{{full, resumed}, {full + ".adam.json", resumed + ".adam.json"}} {
		if !bytes.Equal(readContinuationFile(t, pair[0]), readContinuationFile(t, pair[1])) {
			t.Fatalf("counterfactual-group resume diverged: %s vs %s", pair[0], pair[1])
		}
	}
	state, err := training.ReadChatTrainingState(first + ".adam.json")
	if err != nil || state.SamplingMode != training.CounterfactualGroupSamplingMode {
		t.Fatalf("sampler mode not pinned in saved state: state=%+v err=%v", state, err)
	}
}

func TestCounterfactualPairSamplerAlwaysPairsSameQuestionWithDifferentLabels(t *testing.T) {
	rows := []dataset.DialogExample{
		{Category: "size-basic", Question: "甲球比乙球大。甲球比丙球大吗？", Answer: "是", Messages: []dataset.Message{{Role: "user", Content: "甲球比乙球大。甲球比丙球大吗？"}}},
		{Category: "size-basic", Question: "乙球比甲球大。甲球比丙球大吗？", Answer: "否", Messages: []dataset.Message{{Role: "user", Content: "乙球比甲球大。甲球比丙球大吗？"}}},
		{Category: "size-basic", Question: "丁球比戊球大。甲球比丙球大吗？", Answer: "无法确定", Messages: []dataset.Message{{Role: "user", Content: "丁球比戊球大。甲球比丙球大吗？"}}},
		{Category: "info-basic", Question: "甲兔在教室。甲兔在客厅吗？", Answer: "是", Messages: []dataset.Message{{Role: "user", Content: "甲兔在教室。甲兔在客厅吗？"}}},
		{Category: "info-basic", Question: "甲兔不在教室。甲兔在客厅吗？", Answer: "否", Messages: []dataset.Message{{Role: "user", Content: "甲兔不在教室。甲兔在客厅吗？"}}},
	}
	pairs, categories, questions, err := training.BuildChatCounterfactualPairs(rows)
	if err != nil {
		t.Fatal(err)
	}
	if len(categories) != 2 || training.CountCounterfactualQuestionPairs(questions) != 2 {
		t.Fatalf("unexpected pair index: categories=%v questions=%v", categories, questions)
	}
	rng := rand.New(rand.NewSource(19))
	for range 500 {
		left, right := training.SampleChatCounterfactualPair(rng, pairs, categories, questions)
		if rows[left].Category != rows[right].Category || rows[left].Answer == rows[right].Answer || training.CounterfactualQueryKey(rows[left]) != training.CounterfactualQueryKey(rows[right]) {
			t.Fatalf("not a valid opposing pair: left=%+v right=%+v", rows[left], rows[right])
		}
	}
}

func TestTrainChatCounterfactualPairSamplerExactResume(t *testing.T) {
	f := newCounterfactualPairFixture(t)
	full, first, resumed := f.path("pair-full.json"), f.path("pair-first.json"), f.path("pair-resumed.json")
	args := func(out string, steps int, extra ...string) []string {
		base := f.args(out, steps, "-batch", "4", "-workers", "2", "-sample-counterfactual-pairs", "-save-state")
		return append(base, extra...)
	}
	runContinuation(t, args(full, 4))
	runContinuation(t, args(first, 2))
	runContinuation(t, args(resumed, 2, "-init", first, "-resume-state", first+".adam.json"))
	for _, pair := range [][2]string{{full, resumed}, {full + ".adam.json", resumed + ".adam.json"}} {
		if !bytes.Equal(readContinuationFile(t, pair[0]), readContinuationFile(t, pair[1])) {
			t.Fatalf("counterfactual-pair resume diverged: %s vs %s", pair[0], pair[1])
		}
	}
	state, err := training.ReadChatTrainingState(first + ".adam.json")
	if err != nil || state.SamplingMode != training.CounterfactualPairSamplingMode {
		t.Fatalf("pair sampler mode not pinned in saved state: state=%+v err=%v", state, err)
	}
}

func TestTrainChatStateRejectsMismatchedInputs(t *testing.T) {
	f := newContinuationFixture(t)
	first := f.path("first.json")
	runContinuation(t, f.args(first, 1, "-save-state"))
	statePath := first + ".adam.json"
	otherData, otherPersona, changedModel, changedTok := f.path("other.jsonl"), f.path("other-persona.json"), f.path("changed.json"), f.path("changed-tok.json")
	writeContinuationFile(t, otherData, append(readContinuationFile(t, f.train), '\n'))
	writeContinuationFile(t, otherPersona, append(readContinuationFile(t, f.persona), '\n'))
	writeContinuationFile(t, changedModel, append(readContinuationFile(t, first), '\n'))
	model, tok, err := training.LoadCheckpoint(first)
	if err != nil {
		t.Fatal(err)
	}
	chars := slices.Clone(tok.Chars)
	chars[0], chars[1] = chars[1], chars[0]
	moved, err := tokenizer.FromVocabulary(string(chars))
	if err != nil {
		t.Fatal(err)
	}
	moved.ByteFallback = tok.ByteFallback
	if err = training.SaveCheckpoint(changedTok, model, moved); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		name, want string
		extra      []string
	}{
		{"dataset", "dataset_sha256", []string{"-data", otherData}},
		{"persona", "persona_sha256", []string{"-persona", otherPersona}},
		{"seed", "seed", []string{"-seed", "1"}},
		{"batch", "batch", []string{"-batch", "4"}},
		{"workers", "workers", []string{"-workers", "1"}},
		{"learning-rate", "lr", []string{"-lr", "0.003"}},
		{"final-answer-weight", "final_answer_weight", []string{"-final-answer-weight", "2"}},
		{"model-bytes", "checkpoint SHA256", []string{"-init", changedModel}},
		{"token-order", "checkpoint SHA256", []string{"-init", changedTok}},
		{"config", "config/vocabulary", []string{"-dim", "8"}},
		{"grow-layer", "-grow-layer", []string{"-grow-layer"}},
		{"missing-init", "requires -init", []string{"-init", ""}},
		{"missing-tokenizer", "requires -init and -tokenizer-from-init", []string{"-tokenizer-from-init=false"}},
		{"empty-resume", "requires a path", []string{"-resume-state", ""}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			out := f.path("reject-" + tc.name + ".json")
			args := f.args(out, 1, "-init", first, "-resume-state", statePath)
			err := trainChatCommand(append(args, tc.extra...))
			if err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("wanted %q error, got %v", tc.want, err)
			}
			if _, err := os.Stat(out); !os.IsNotExist(err) {
				t.Fatalf("failed resume wrote output, stat result %v", err)
			}
		})
	}
}

func TestTrainChatStateRejectsCorruptFormat(t *testing.T) {
	f := newContinuationFixture(t)
	first := f.path("first.json")
	runContinuation(t, f.args(first, 1, "-save-state"))
	raw := readContinuationFile(t, first+".adam.json")
	for _, tc := range []struct {
		name, field, value, want string
		envelope, repairDigest   bool
	}{
		{name: "version", field: "version", value: "999", want: "unsupported training-state version", envelope: true},
		{name: "checksum", field: "m", value: "[1]", want: "payload SHA256", repairDigest: false},
		{name: "mismatch-count", field: "m", value: "[1]", want: "moment count", repairDigest: true},
		{name: "nonfinite", field: "m", value: "[1e999]", want: "m:", repairDigest: true},
		{name: "null", field: "m", value: "[null]", want: "null", repairDigest: true},
		{name: "negative-variance", field: "v", value: "$NEGATIVE_VARIANCE", want: "negative second moment", repairDigest: true},
		{name: "invalid-step", field: "step", value: "0", want: "invalid training step", repairDigest: true},
		{name: "overflow", field: "step", value: "9223372036854775807", want: "step", repairDigest: true},
		{name: "invalid-lr", field: "lr", value: "0", want: "learning rate", repairDigest: true},
		{name: "missing-seed", field: "seed", want: "missing field", repairDigest: true},
		{name: "unknown-field", field: "Step", value: "1", want: "unknown field", repairDigest: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var envelope map[string]json.RawMessage
			if err := json.Unmarshal(raw, &envelope); err != nil {
				t.Fatal(err)
			}
			if tc.envelope {
				envelope[tc.field] = json.RawMessage(tc.value)
			} else {
				var payload map[string]json.RawMessage
				if err := json.Unmarshal(envelope["payload"], &payload); err != nil {
					t.Fatal(err)
				}
				switch tc.value {
				case "":
					delete(payload, tc.field)
				case "$NEGATIVE_VARIANCE":
					var variances []float64
					if err := json.Unmarshal(payload["v"], &variances); err != nil {
						t.Fatal(err)
					}
					variances[0] = -1
					updated, err := json.Marshal(variances)
					if err != nil {
						t.Fatal(err)
					}
					payload[tc.field] = updated
				default:
					payload[tc.field] = json.RawMessage(tc.value)
				}
				updated, err := json.Marshal(payload)
				if err != nil {
					t.Fatal(err)
				}
				envelope["payload"] = updated
				if tc.repairDigest {
					envelope["payload_sha256"] = json.RawMessage(fmt.Sprintf("\"%x\"", sha256.Sum256(updated)))
				}
			}
			updated, err := json.Marshal(envelope)
			if err != nil {
				t.Fatal(err)
			}
			corrupt := f.path("corrupt.adam.json")
			writeContinuationFile(t, corrupt, updated)
			err = trainChatCommand(f.args(f.path("out.json"), 1, "-init", first, "-resume-state", corrupt))
			if err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("wanted %q error, got %v", tc.want, err)
			}
		})
	}
}

func TestTrainChatStateProtectsInputPaths(t *testing.T) {
	f := newContinuationFixture(t)
	out := f.path("model.json")
	sidecar := out + ".adam.json"
	rows := readContinuationFile(t, f.train)
	writeContinuationFile(t, sidecar, rows)
	err := trainChatCommand(f.args(out, 1, "-save-state", "-data", sidecar))
	if err == nil || !strings.Contains(err.Error(), "overwrite") {
		t.Fatalf("state sidecar could overwrite dataset, got %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, sidecar), rows) {
		t.Fatal("dataset was overwritten")
	}
	out = f.path("hardlink-model.json")
	sidecar = out + ".adam.json"
	if err = os.Link(f.persona, sidecar); err != nil {
		t.Fatal(err)
	}
	persona := readContinuationFile(t, f.persona)
	err = trainChatCommand(f.args(out, 1, "-save-state"))
	if err == nil || !strings.Contains(err.Error(), "overwrite") {
		t.Fatalf("state sidecar could alias persona, got %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, f.persona), persona) {
		t.Fatal("persona was overwritten")
	}

	out = f.path("snapshot.json")
	snapshotState := f.path("snapshot-step000001.json.adam.json")
	init := readContinuationFile(t, f.base)
	writeContinuationFile(t, snapshotState, init)
	err = trainChatCommand(f.args(out, 2, "-init", snapshotState, "-save-state", "-save-every", "1"))
	if err == nil || !strings.Contains(err.Error(), "overwrite") {
		t.Fatalf("snapshot sidecar could overwrite initializer, got %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, snapshotState), init) {
		t.Fatal("initializer was overwritten")
	}
	if _, err = os.Stat(f.path("snapshot-step000001.json")); !os.IsNotExist(err) {
		t.Fatalf("colliding snapshot wrote output, stat result %v", err)
	}
}

func TestTrainChatStateSaveFailurePreservesCheckpoint(t *testing.T) {
	f := newContinuationFixture(t)
	out := f.path("model.json")
	before := readContinuationFile(t, f.base)
	writeContinuationFile(t, out, before)
	sidecar := out + ".adam.json"
	if err := os.Mkdir(sidecar, 0700); err != nil {
		t.Fatal(err)
	}
	err := trainChatCommand(f.args(out, 1, "-save-state"))
	if err == nil || !strings.Contains(err.Error(), "not a regular file") {
		t.Fatalf("wanted explicit sidecar write failure, got %v", err)
	}
	if !bytes.Equal(before, readContinuationFile(t, out)) {
		t.Fatal("sidecar staging failure overwrote previous checkpoint")
	}

	other := f.path("locked.json")
	writeContinuationFile(t, other, before)
	lock := other + ".adam.json.lock"
	writeContinuationFile(t, lock, []byte("another publisher"))
	err = trainChatCommand(f.args(other, 1, "-save-state"))
	if err == nil || !strings.Contains(err.Error(), "publish lock") {
		t.Fatalf("wanted explicit publish conflict, got %v", err)
	}
	if !bytes.Equal(before, readContinuationFile(t, other)) || string(readContinuationFile(t, lock)) != "another publisher" {
		t.Fatal("publish conflict overwrote existing artifacts")
	}
}
