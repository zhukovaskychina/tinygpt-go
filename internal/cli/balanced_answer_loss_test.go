package cli

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/loss"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestTrainChatAcceptsBalancedFinalLabelSpanLoss(t *testing.T) {
	dir := t.TempDir()
	persona := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	personaBytes, err := json.Marshal(persona)
	if err != nil {
		t.Fatal(err)
	}
	personaPath := filepath.Join(dir, "persona.json")
	if err := os.WriteFile(personaPath, personaBytes, 0600); err != nil {
		t.Fatal(err)
	}
	answers := []string{"是", "否", "无法确定"}
	file, err := os.Create(filepath.Join(dir, "train.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	encoder := json.NewEncoder(file)
	for i, answer := range answers {
		example := dataset.DialogExample{ID: string(rune('a' + i)), Category: "reasoning", Messages: []dataset.Message{
			{Role: "user", Content: "请根据已知信息回答。这个结论能确定吗？"},
			{Role: "assistant", Content: "推导：根据已知信息判断；答案：" + answer + "。"},
		}}
		if err := encoder.Encode(example); err != nil {
			file.Close()
			t.Fatal(err)
		}
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "balanced.json")
	args := []string{"-data", filepath.Join(dir, "train.jsonl"), "-persona", personaPath,
		"-dim", "4", "-layers", "1", "-steps", "1", "-save-every", "0", "-loss-samples", "3",
		"-balance-final-label-span", "-out", out}
	if err := trainChatCommand(args); err != nil {
		t.Fatalf("training rejected balanced final-label loss: %v", err)
	}
	if _, _, err := training.LoadCheckpoint(out); err != nil {
		t.Fatalf("balanced-label training did not save a loadable checkpoint: %v", err)
	}
}

func TestBalancedFinalLabelSpanHasEqualTotalWeight(t *testing.T) {
	persona := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	for _, label := range []string{"是", "否", "无法确定"} {
		content := "推导：根据已知信息判断；答案：" + label + "。"
		tok := tokenizer.NewTokenizer(persona.Prefix() + "问：答：问题？" + content + "\n�")
		example := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "问题？"}, {Role: "assistant", Content: content}}}
		ids, mask, err := dataset.EncodeDialog(tok, persona, example)
		if err != nil {
			t.Fatal(err)
		}
		weights, err := loss.BalancedFinalLabelSpanWeights(tok, ids, mask)
		if err != nil {
			t.Fatal(err)
		}
		prefix, err := tok.Encode(persona.Prefix() + "问：问题？\n答：推导：根据已知信息判断；答案：")
		if err != nil {
			t.Fatal(err)
		}
		start := 1 + len(prefix) // dataset.EncodeDialog prepends tokenizer.BOS.
		labelIDs, err := tok.Encode(label)
		if err != nil {
			t.Fatal(err)
		}
		if len(labelIDs) != len([]rune(label)) {
			t.Fatalf("label %q is not one token per character", label)
		}
		var mass float64
		for _, weight := range weights[start : start+len(labelIDs)] {
			mass += weight
		}
		if mass != 1 {
			t.Fatalf("label %q loss mass=%g; want 1", label, mass)
		}
		for _, weight := range weights[start : start+len(labelIDs)] {
			if weight != 1/float64(len(labelIDs)) {
				t.Fatalf("label %q token weight=%g; want %g", label, weight, 1/float64(len(labelIDs)))
			}
		}
		if weights[start+len(labelIDs)] != 1 {
			t.Fatalf("punctuation after label was reweighted: %g", weights[start+len(labelIDs)])
		}
	}
}

func TestBalancedFinalLabelSpanRejectsNonCanonicalTargets(t *testing.T) {
	persona := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	tok := tokenizer.NewTokenizer(persona.Prefix() + "问：答：问题？普通回答。\n�")
	example := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "问题？"}, {Role: "assistant", Content: "普通回答。"}}}
	ids, mask, err := dataset.EncodeDialog(tok, persona, example)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := loss.BalancedFinalLabelSpanWeights(tok, ids, mask); err == nil {
		t.Fatal("non-canonical target must not silently receive balanced-label weighting")
	}
}
