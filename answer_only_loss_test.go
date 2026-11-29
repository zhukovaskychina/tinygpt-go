package main

import (
	"math"
	"strings"
	"testing"
)

func TestAnswerOnlyValueMaskKeepsAllClassTokensAndBaselineScale(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	tok := NewTokenizer(p.Prefix() + "问：请判断乙球比丁球大吗？答：\n答案是否无法确定。推导根据已知信息判断；")
	for _, label := range []string{"是", "否", "无法确定"} {
		ex := DialogExample{Messages: []Message{{Role: "user", Content: "请判断乙球比丁球大吗？"}, {Role: "assistant", Content: "答案：" + label + "。"}}}
		ids, fullMask, err := encodeDialog(tok, p, ex)
		if err != nil {
			t.Fatal(err)
		}
		baseWeights, err := decisionWeights(tok, ids, fullMask, .5)
		if err != nil {
			t.Fatal(err)
		}
		valueMask, normalizer, err := answerOnlyValueMask(tok, ids, fullMask, baseWeights)
		if err != nil {
			t.Fatal(err)
		}
		valueIDs := 0
		for i := range valueMask {
			if valueMask[i] {
				valueIDs++
				if !fullMask[i] {
					t.Fatal("answer-only mask selected a non-target position")
				}
			} else if fullMask[i] && i < len(ids)-1 {
				// Formatting, punctuation, newline, and EOS have no direct loss.
			}
		}
		labelIDs, err := tok.Encode(label)
		if err != nil {
			t.Fatal(err)
		}
		if valueIDs != len(labelIDs) {
			t.Fatalf("%q: selected %d tokens, want entire %d-token label", label, valueIDs, len(labelIDs))
		}
		wantNorm := 0.0
		for i, selected := range fullMask {
			if selected {
				wantNorm += baseWeights[i]
			}
		}
		if math.Abs(normalizer-wantNorm) > 1e-12 {
			t.Fatalf("%q: normalizer=%g want original full-target mass %g", label, normalizer, wantNorm)
		}
		if !valueMaskContainsDecoded(t, tok, ids, valueMask, label) {
			t.Fatalf("mask does not select exactly %q", label)
		}

		logitsBase, logitsOnly := zeroLogits(len(ids)-1, tok.Size()), zeroLogits(len(ids)-1, tok.Size())
		baseTape, onlyTape := &Tape{}, &Tape{}
		baseLoss, err := weightedMaskedLoss(baseTape, logitsBase, ids[1:], fullMask[1:], baseWeights[1:])
		if err != nil {
			t.Fatal(err)
		}
		onlyLoss, err := weightedMaskedLossNormalized(onlyTape, logitsOnly, ids[1:], valueMask[1:], baseWeights[1:], normalizer)
		if err != nil {
			t.Fatal(err)
		}
		baseTape.Backward(baseLoss)
		onlyTape.Backward(onlyLoss)
		for i, selected := range valueMask[1:] {
			if selected {
				for token := range logitsBase[i] {
					if math.Abs(logitsBase[i][token].Grad-logitsOnly[i][token].Grad) > 1e-12 {
						t.Fatalf("%q token-position gradient changed at %d/%d", label, i, token)
					}
				}
			} else {
				for token := range logitsOnly[i] {
					if logitsOnly[i][token].Grad != 0 {
						t.Fatalf("%q non-answer token has direct gradient", label)
					}
				}
			}
		}
	}
}

func TestAnswerOnlyValueLossStillBackpropagatesThroughPromptContext(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	tok := NewTokenizer(p.Prefix() + "问：请判断乙球比丁球大吗？答：\n答案是否无法确定。")
	ex := DialogExample{Messages: []Message{{Role: "user", Content: "请判断乙球比丁球大吗？"}, {Role: "assistant", Content: "答案：是。"}}}
	ids, mask, err := encodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	weights, err := decisionWeights(tok, ids, mask, .5)
	if err != nil {
		t.Fatal(err)
	}
	valueMask, normalizer, err := answerOnlyValueMask(tok, ids, mask, weights)
	if err != nil {
		t.Fatal(err)
	}
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: len(ids) - 1, Dim: 4, Heads: 2, Layers: 1}, 17)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = m.backwardWeightedNormalized(ids[:len(ids)-1], ids[1:], valueMask[1:], weights[1:], normalizer, true); err != nil {
		t.Fatal(err)
	}
	contextID, ok := tok.ids['乙']
	if !ok {
		t.Fatal("test context token missing from vocabulary")
	}
	gradient := 0.0
	for _, value := range m.token[contextID] {
		gradient += math.Abs(value.Grad)
	}
	if gradient == 0 {
		t.Fatal("answer loss did not backpropagate through the prompt embedding")
	}
}

func TestAnswerOnlyValuesLossRejectsAdamStateSaveAndResume(t *testing.T) {
	base := []string{"-answer-only-values-loss", "-decision-loss-share", "0.5"}
	for _, extra := range [][]string{{"-save-state"}, {"-init", "checkpoint.json", "-tokenizer-from-init", "-resume-state", "state.json"}} {
		args := append(append([]string{}, base...), extra...)
		if err := trainChatCommand(args); err == nil || !strings.Contains(err.Error(), "non-resumable objective") {
			t.Fatalf("expected explicit Adam-state incompatibility, got %v", err)
		}
	}
}

func valueMaskContainsDecoded(t *testing.T, tok *Tokenizer, ids []int, mask []bool, label string) bool {
	t.Helper()
	var selected []int
	for i, ok := range mask {
		if ok {
			selected = append(selected, ids[i])
		}
	}
	decoded, err := tok.DecodeStrict(selected)
	return err == nil && decoded == label
}

func zeroLogits(positions, vocab int) matrix {
	out := make(matrix, positions)
	for i := range out {
		out[i] = make([]*Value, vocab)
		for j := range out[i] {
			out[i][j] = &Value{}
		}
	}
	return out
}
