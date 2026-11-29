package cli

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestTrainChatSameSceneTripletsRunsAndWritesCheckpoint(t *testing.T) {
	dir := t.TempDir()
	persona := filepath.Join(dir, "persona.json")
	personaRaw, _ := json.Marshal(dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "家长"})
	if err := os.WriteFile(persona, personaRaw, 0o600); err != nil {
		t.Fatal(err)
	}
	type item struct{ group, fact, query, answer string }
	items := []item{
		{"world-a", "甲球比乙球大。", "甲球比乙球大吗？", "是"},
		{"world-a", "甲球比乙球大。", "乙球比甲球大吗？", "否"},
		{"world-a", "甲球比乙球大。", "甲球比丙球大吗？", "无法确定"},
		{"world-b", "丁球比戊球大。", "丁球比戊球大吗？", "是"},
		{"world-b", "丁球比戊球大。", "戊球比丁球大吗？", "否"},
		{"world-b", "丁球比戊球大。", "丁球比己球大吗？", "无法确定"},
	}
	train := filepath.Join(dir, "train.jsonl")
	f, err := os.Create(train)
	if err != nil {
		t.Fatal(err)
	}
	for i, item := range items {
		factScene := item.group + "/" + item.fact
		example := dataset.DialogExample{
			ID: fmt.Sprintf("%s-%d", item.group, i), Category: "size-label-" + item.answer,
			Group: item.group, FactScene: factScene, Question: "请根据已知信息回答。" + item.fact + item.query,
			Answer: item.answer, Messages: []dataset.Message{{Role: "user", Content: "请根据已知信息回答。" + item.fact + item.query}, {Role: "assistant", Content: "答案：" + item.answer + "。"}},
		}
		if err := json.NewEncoder(f).Encode(example); err != nil {
			_ = f.Close()
			t.Fatal(err)
		}
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "scene-triplets.json")
	args := []string{"-data", train, "-persona", persona, "-dim", "4", "-layers", "1", "-steps", "1", "-batch", "8", "-workers", "4", "-seed", "42", "-sample-same-scene-triplets", "-save-every", "0", "-loss-samples", "1", "-out", out}
	if err := trainChatCommand(args); err != nil {
		t.Fatal(err)
	}
	if _, _, err := training.LoadCheckpoint(out); err != nil {
		t.Fatalf("sampler run did not save a loadable checkpoint: %v", err)
	}
}

func TestTrainChatSameSceneTripletsRejectsOtherBatchOrLossProfiles(t *testing.T) {
	if err := trainChatCommand([]string{"-sample-same-scene-triplets", "-batch", "6"}); err == nil {
		t.Fatal("same-scene triplet sampler accepted a batch other than eight")
	}
	if err := trainChatCommand([]string{"-sample-same-scene-triplets", "-decision-loss-share", "0.5"}); err == nil {
		t.Fatal("same-scene sampler accepted a simultaneous loss-profile change")
	}
	if err := trainChatCommand([]string{"-sample-same-scene-triplets", "-save-state"}); err == nil {
		t.Fatal("same-scene sampler accepted optim.Adam state saving despite requiring fresh-optim.Adam A/B arms")
	}
}

func TestChatTrainingFixedVocabularyAndResume(t *testing.T) {
	dir := t.TempDir()
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	data, _ := json.Marshal(p)
	persona := filepath.Join(dir, "persona.json")
	if err := os.WriteFile(persona, data, 0600); err != nil {
		t.Fatal(err)
	}
	ex := dataset.DialogExample{ID: "tiny", Category: "test", Messages: []dataset.Message{{Role: "user", Content: "你好"}, {Role: "assistant", Content: "好"}}}
	data, _ = json.Marshal(ex)
	train := filepath.Join(dir, "train.jsonl")
	if err := os.WriteFile(train, data, 0600); err != nil {
		t.Fatal(err)
	}
	vocab := filepath.Join(dir, "vocab.txt")
	inventory := p.Prefix() + "问：答：你好未训练字\n�"
	if err := os.WriteFile(vocab, []byte(inventory), 0600); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "model.json")
	args := []string{"-data", train, "-persona", persona, "-vocab", vocab, "-dim", "4", "-layers", "1", "-steps", "1", "-save-every", "0", "-loss-samples", "1", "-out", out}
	if err := trainChatCommand(args); err != nil {
		t.Fatal(err)
	}
	m, tok, err := training.LoadCheckpoint(out)
	if err != nil {
		t.Fatal(err)
	}
	if m.Config.Context != 4096 || string(tok.Chars) != string(tokenizer.NewTokenizer(inventory).Chars) {
		t.Fatal("fixed vocabulary or context changed")
	}
	if err := trainChatCommand(append(args, "-init", out)); err != nil {
		t.Fatal("matching initialization rejected", err)
	}
	if err := os.WriteFile(vocab, []byte(inventory+"外"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := trainChatCommand(append(args, "-init", out)); err == nil {
		t.Fatal("mismatched vocabulary accepted")
	}
}

func TestTrainingUsesExactV2TokenizerWithoutBypassingConfig(t *testing.T) {
	dir := t.TempDir()
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	data, _ := json.Marshal(p)
	persona := filepath.Join(dir, "persona.json")
	if err := os.WriteFile(persona, data, 0600); err != nil {
		t.Fatal(err)
	}
	old := tokenizer.NewTokenizer(p.Prefix() + "问：答：你好\n�")
	base, err := model.NewGPT(model.Config{VocabSize: old.Size(), Context: 4096, Dim: 4, Heads: 4, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	m, tok, err := extendProtocolModel(base, old, 42)
	if err != nil {
		t.Fatal(err)
	}
	source := filepath.Join(dir, "v2.json")
	if err = training.SaveCheckpoint(source, m, tok); err != nil {
		t.Fatal(err)
	}
	ex := dataset.DialogExample{ID: "ASCII", Category: "test", Messages: []dataset.Message{{Role: "user", Content: `{"jsonrpc":"2.0","method":"tools/list","params":{}}`}, {Role: "assistant", Content: "ABC_xyz-123"}}}
	data, _ = json.Marshal(ex)
	train := filepath.Join(dir, "train.jsonl")
	if err = os.WriteFile(train, data, 0600); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "trained.json")
	args := []string{"-data", train, "-persona", persona, "-dim", "4", "-layers", "1", "-init", source, "-out", out, "-steps", "1", "-save-every", "0", "-loss-samples", "1"}
	if err = trainChatCommand(args); err == nil {
		t.Fatal("silently rebuilt different tokenizer for v2 init")
	}
	if err = trainChatCommand(append(args, "-tokenizer-from-init")); err != nil {
		t.Fatal(err)
	}
	_, restored, err := training.LoadCheckpoint(out)
	if err != nil || !tokenizer.SameTokenizer(tok, restored) {
		t.Fatal("v2 training changed token IDs", err)
	}
	if err = trainChatCommand(append(args, "-tokenizer-from-init", "-dim", "8")); err == nil {
		t.Fatal("v2 init ignored dimension mismatch")
	}
}
