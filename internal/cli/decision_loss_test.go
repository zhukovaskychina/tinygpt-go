package cli

import (
	"bytes"
	"encoding/json"
	"math"
	"testing"
	"tinygpt/internal/autograd"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/loss"
	"tinygpt/internal/model"
	"tinygpt/internal/optim"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestDecisionLossExactResumeAndLegacyState(t *testing.T) {
	f := newContinuationFixture(t)
	p, err := dataset.LoadPersona(f.persona)
	if err != nil {
		t.Fatal(err)
	}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问答：\n答案是否无法确定。第01234题🧩")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 4, Layers: 1, Fused: true}, 5)
	if err != nil {
		t.Fatal(err)
	}
	if err = training.SaveCheckpoint(f.base, m, tok); err != nil {
		t.Fatal(err)
	}
	var data bytes.Buffer
	for i, label := range []string{"是", "否", "无法确定", "是", "否"} {
		json.NewEncoder(&data).Encode(dataset.DialogExample{ID: label, Category: "class", Messages: []dataset.Message{{Role: "user", Content: "第" + string(rune('0'+i)) + "题🧩"}, {Role: "assistant", Content: "答案：" + label + "。"}}})
	}
	writeContinuationFile(t, f.train, data.Bytes())
	full, first, resumed := f.path("loss-full.json"), f.path("loss-first.json"), f.path("loss-resumed.json")
	extra := []string{"-final-answer-weight", "1", "-decision-loss-share", "0.5", "-save-state"}
	runContinuation(t, f.args(full, 4, extra...))
	runContinuation(t, f.args(first, 2, extra...))
	runContinuation(t, f.args(resumed, 2, append(extra, "-init", first, "-resume-state", first+".adam.json")...))
	if !bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, resumed)) || !bytes.Equal(readContinuationFile(t, full+".adam.json"), readContinuationFile(t, resumed+".adam.json")) {
		t.Fatal("decision objective resume diverged")
	}
	if err = trainChatCommand(f.args(f.path("wrong-share.json"), 1, "-final-answer-weight", "1", "-decision-loss-share", "0.25", "-init", first, "-resume-state", first+".adam.json")); err == nil {
		t.Fatal("changed decision objective accepted for exact continuation")
	}
	// Build an actual v1 envelope by removing fields introduced in v2–v4. Legacy
	// defaults to share0 and the legacy sampler/profile; the payload digest remains authoritative.
	var envelope training.ChatTrainingEnvelope
	json.Unmarshal(readContinuationFile(t, first+".adam.json"), &envelope)
	var payload map[string]json.RawMessage
	json.Unmarshal(envelope.Payload, &payload)
	delete(payload, "decision_loss_share")
	delete(payload, "trace_loss_profile")
	delete(payload, "sampling_mode")
	envelope.Payload, _ = json.Marshal(payload)
	envelope.PayloadSHA = training.TrainingDigest(envelope.Payload)
	envelope.Version = 1
	raw, _ := json.Marshal(envelope)
	legacy, err := training.DecodeChatTrainingState(raw)
	if err != nil || legacy.DecisionLossShare != 0 {
		t.Fatalf("legacy read: %v", err)
	}
	options := legacy.ChatTrainingOptions
	if err = legacy.RestoreAdam(optim.NewAdam(m.Parameters, options.LR), options, 1); err != nil {
		t.Fatal(err)
	}
	envelope.Version = 2
	raw, _ = json.Marshal(envelope)
	if _, err = training.DecodeChatTrainingState(raw); err == nil {
		t.Fatal("v2 missing decision share accepted")
	}
}

func TestDecisionLossShareIndependentOfLabelLength(t *testing.T) {
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：\n答案是否无法确定。推导根据已知信息判断；")
	for _, prefix := range []string{"答案：", "推导：根据已知信息判断；答案："} {
		for _, label := range []string{"是", "否", "无法确定"} {
			ex := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "答案：否。"}, {Role: "assistant", Content: prefix + label + "。"}}}
			ids, mask, err := dataset.EncodeDialog(tok, p, ex)
			if err != nil {
				t.Fatal(err)
			}
			weights, err := loss.DecisionWeights(tok, ids, mask, .5)
			if err != nil {
				t.Fatal(err)
			}
			total, decision, k := 0.0, 0.0, 0
			for i, w := range weights {
				if mask[i] {
					total += w
					if w != 1 {
						expected, _ := tok.SingleRuneID([]rune(label)[0])
						if ids[i] != expected {
							t.Fatal("weight applied to a token other than the class initial")
						}
						decision += w
						k++
					}
				} else if w != 1 {
					t.Fatal("weighted user text")
				}
			}
			if k != 1 || math.Abs(decision/total-.5) > 1e-12 {
				t.Fatalf("%s%s: share=%g count=%d", prefix, label, decision/total, k)
			}
			// Independently check dL/dz for uniform logits: alpha*(p-target),
			// after the same one-position shift used by actual chat training.
			logits := make(autograd.Matrix, len(ids)-1)
			var first int
			for i := range logits {
				logits[i] = make([]*autograd.Value, tok.Size())
				for j := range logits[i] {
					logits[i][j] = &autograd.Value{}
				}
				if weights[i+1] != 1 && mask[i+1] {
					first = i
				}
			}
			tape := &autograd.Tape{}
			loss, err := model.WeightedMaskedLoss(tape, logits, ids[1:], mask[1:], weights[1:])
			if err != nil {
				t.Fatal(err)
			}
			tape.Backward(loss)
			want := .5 * (1/float64(tok.Size()) - 1)
			if math.Abs(logits[first][ids[first+1]].Grad-want) > 1e-12 {
				t.Fatal("decision gradient has incorrect loss share")
			}
		}
	}
}

func TestDecisionLossRejectsWhitespaceBeforeClass(t *testing.T) {
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	for _, answer := range []string{"推导：依据；答案： 是。", "推导：依据；答案：是 。", "推导：依据；答案：\t是。"} {
		tok := tokenizer.NewTokenizer(p.Prefix() + "问答：\n是否无法确定" + answer)
		ex := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "是"}, {Role: "assistant", Content: answer}}}
		ids, mask, err := dataset.EncodeDialog(tok, p, ex)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = loss.DecisionWeights(tok, ids, mask, .5); err == nil {
			t.Fatalf("ambiguous decision position accepted: %q", answer)
		}
	}
}

func TestDecisionLossMultiTurnAndByteFallbackGuard(t *testing.T) {
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问答：\n答案是否无法确定。")
	ex := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "是"}, {Role: "assistant", Content: "答案：是。"}, {Role: "user", Content: "否"}, {Role: "assistant", Content: "答案：无法确定。"}}}
	ids, mask, err := dataset.EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	weights, err := loss.DecisionWeights(tok, ids, mask, .5)
	if err != nil {
		t.Fatal(err)
	}
	sum := 0.0
	for i, w := range weights {
		if mask[i] {
			sum += w
		}
	}
	count := 0
	for i, w := range weights {
		if mask[i] && w != 1 {
			count++
			if math.Abs(w/sum-.25) > 1e-12 {
				t.Fatal("multiturn decision share")
			}
		}
	}
	if count != 2 {
		t.Fatal("wrong decision count")
	}
	fallback, err := tokenizer.ProtocolTokenizer(tokenizer.NewTokenizer(p.Prefix() + "问答：\n答案。"))
	if err != nil {
		t.Fatal(err)
	}
	ids, mask, err = dataset.EncodeDialog(fallback, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = loss.DecisionWeights(fallback, ids, mask, .5); err == nil {
		t.Fatal("byte fragments mistaken for distinct class decisions")
	}
}

func TestDecisionLossRejectsNonClassAnswers(t *testing.T) {
	tok := tokenizer.NewTokenizer("问答：\n角色我叫兔在上海上小学三年级爸爸父。答案是否无法确定不知道，")
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	ex := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: "是"}, {Role: "assistant", Content: "答案：不知道。"}}}
	ids, mask, err := dataset.EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := loss.DecisionWeights(tok, ids, mask, .5); err == nil {
		t.Fatal("non-class answer accepted")
	}
	for _, share := range []float64{-1, 1, math.NaN(), math.Inf(1)} {
		if _, err := loss.DecisionWeights(tok, ids, mask, share); err == nil {
			t.Fatal("invalid share")
		}
	}
}
