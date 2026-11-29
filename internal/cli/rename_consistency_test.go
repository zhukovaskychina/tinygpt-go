package cli

import (
	"math"
	"strings"
	"testing"
	"tinygpt/internal/autograd"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/loss"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestSymmetricRenameConsistencyKLIsSymmetricAndZeroForEqualDistributions(t *testing.T) {
	leftData := []float64{2.1, -0.7, 0.4, 1.3}
	rightData := []float64{-0.2, 1.7, 0.9, -1.1}
	evaluate := func(a, b []float64, backward bool) (float64, []float64) {
		tape := &autograd.Tape{}
		left, right := make([]*autograd.Value, len(a)), make([]*autograd.Value, len(b))
		for i := range a {
			left[i], right[i] = &autograd.Value{Data: a[i]}, &autograd.Value{Data: b[i]}
		}
		loss, err := loss.SymmetricRenameConsistencyKL(tape, left, right)
		if err != nil {
			t.Fatal(err)
		}
		if !backward {
			return loss.Data, nil
		}
		tape.Backward(loss)
		grads := make([]float64, 0, len(a)+len(b))
		for _, v := range append(left, right...) {
			grads = append(grads, v.Grad)
		}
		return loss.Data, grads
	}

	loss, gradients := evaluate(leftData, rightData, true)
	swapped, _ := evaluate(rightData, leftData, false)
	if !(loss > 0) || math.Abs(loss-swapped) > 1e-12 {
		t.Fatalf("symmetric KL loss=%g swapped=%g; want positive, swap-invariant loss", loss, swapped)
	}
	equal, _ := evaluate(leftData, leftData, false)
	if math.Abs(equal) > 1e-12 {
		t.Fatalf("identical logits should have zero consistency loss, got %g", equal)
	}
	for i, grad := range gradients {
		if !autograd.Finite(grad) {
			t.Fatalf("gradient[%d] is not finite: %g", i, grad)
		}
	}

	epsilon := 1e-6
	values := append(append([]float64(nil), leftData...), rightData...)
	for i := range values {
		plus, minus := append([]float64(nil), values...), append([]float64(nil), values...)
		plus[i] += epsilon
		minus[i] -= epsilon
		lp, _ := evaluate(plus[:len(leftData)], plus[len(leftData):], false)
		lm, _ := evaluate(minus[:len(leftData)], minus[len(leftData):], false)
		numeric := (lp - lm) / (2 * epsilon)
		if math.Abs(gradients[i]-numeric) > 2e-6 {
			t.Fatalf("gradient[%d]=%.9g numerical=%.9g", i, gradients[i], numeric)
		}
	}
}

func TestBuildRenameConsistencyPairsMatchesOnlyEquivalentDisjointEntities(t *testing.T) {
	makeRow := func(id, category, answer, scene, querySubject, queryObject, question string) dataset.DialogExample {
		return dataset.DialogExample{
			ID: id, Category: category, Answer: answer, FactScene: scene,
			QuerySubject: querySubject, QueryObject: queryObject, Question: question,
			Messages: []dataset.Message{{Role: "user", Content: question}, {Role: "assistant", Content: "答案：" + answer + "。"}},
		}
	}
	rows := []dataset.DialogExample{
		makeRow("yes-ab", "size-label-是", "是", `["size",[["甲球","乙球"]]]`, "甲球", "乙球", "甲球比乙球大吗？"),
		makeRow("yes-cd", "size-label-是", "是", `["size",[["丙球","丁球"]]]`, "丙球", "丁球", "丙球比丁球大吗？"),
		makeRow("yes-ac", "size-label-是", "是", `["size",[["甲球","丙球"]]]`, "甲球", "丙球", "甲球比丙球大吗？"),
		makeRow("no-ab", "size-label-否", "否", `["size",[["甲球","乙球"]]]`, "乙球", "甲球", "乙球比甲球大吗？"),
		makeRow("no-cd", "size-label-否", "否", `["size",[["丙球","丁球"]]]`, "丁球", "丙球", "丁球比丙球大吗？"),
		makeRow("unknown-abx", "size-label-无法确定", "无法确定", `["size",[["甲球","乙球"]]]`, "甲球", "戊球", "甲球比戊球大吗？"),
		makeRow("unknown-cdy", "size-label-无法确定", "无法确定", `["size",[["丙球","丁球"]]]`, "丙球", "己球", "丙球比己球大吗？"),
	}
	pairs, categories, digest, err := loss.BuildRenameConsistencyPairs(rows)
	if err != nil {
		t.Fatal(err)
	}
	if len(categories) != 3 || digest == "" {
		t.Fatalf("categories=%v digest=%q; want all three answer classes and a stable index digest", categories, digest)
	}
	if got := loss.CountRenameConsistencyPairs(pairs); got != 3 {
		t.Fatalf("got %d pairs, want only yes-ab/yes-cd, no-ab/no-cd and unknown-abx/unknown-cdy", got)
	}
	for category, categoryPairs := range pairs {
		for _, pair := range categoryPairs {
			left, right := rows[pair.Left], rows[pair.Right]
			if left.Category != category || right.Category != category || left.Answer != right.Answer {
				t.Fatalf("pair crosses answer group: %+v / %+v", left, right)
			}
			if left.ID == "yes-ac" || right.ID == "yes-ac" {
				t.Fatal("pair builder matched overlapping entity names")
			}
		}
	}
	if _, _, _, err := loss.BuildRenameConsistencyPairs(append(rows, rows[0])); err == nil {
		t.Fatal("expected duplicate IDs to be rejected before creating a reproducible pair index")
	}
	withExtraTurn := append([]dataset.DialogExample(nil), rows...)
	withExtraTurn[0].Messages = append(append([]dataset.Message(nil), rows[0].Messages...), dataset.Message{Role: "assistant", Content: "答案：是。"})
	if _, _, _, err := loss.BuildRenameConsistencyPairs(withExtraTurn); err == nil {
		t.Fatal("pair builder must reject extra conversation turns instead of silently treating them as the same direct task")
	}
}

func TestBuildRenameConsistencyPairsForFrozenSizeTrainingFile(t *testing.T) {
	rows, err := dataset.ReadJSONL[dataset.DialogExample]("data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	pairs, categories, digest, err := loss.BuildRenameConsistencyPairs(rows)
	if err != nil {
		t.Fatal(err)
	}
	if len(rows) != 1600 || len(categories) != 3 || loss.CountRenameConsistencyPairs(pairs) != 774 || digest == "" {
		t.Fatalf("rows=%d categories=%v pairs=%d digest=%q", len(rows), categories, loss.CountRenameConsistencyPairs(pairs), digest)
	}
	want := map[string]int{"size-label-是": 20, "size-label-否": 20, "size-label-无法确定": 734}
	for category, expected := range want {
		if got := len(pairs[category]); got != expected {
			t.Fatalf("category %s has %d disjoint rename pairs, want %d", category, got, expected)
		}
	}
}

func TestTrainChatRenameConsistencyRequiresItsMatchedPairSamplerAndFreshAdam(t *testing.T) {
	for _, test := range []struct {
		name string
		args []string
		want string
	}{
		{name: "weight requires sampler", args: []string{"-rename-consistency-weight", "0.1"}, want: "requires -sample-rename-consistency-pairs"},
		{name: "objective excludes answer-only mask", args: []string{"-sample-rename-consistency-pairs", "-rename-consistency-weight", "0.1", "-answer-only-values-loss", "-decision-loss-share", "0.5", "-batch", "8", "-workers", "4"}, want: "default answer cross-entropy"},
		{name: "sampler requires fresh Adam", args: []string{"-sample-rename-consistency-pairs", "-save-state", "-batch", "8", "-workers", "4"}, want: "fresh Adam"},
		{name: "even paired batch", args: []string{"-sample-rename-consistency-pairs", "-batch", "3"}, want: "even batch"},
	} {
		t.Run(test.name, func(t *testing.T) {
			err := trainChatCommand(test.args)
			if err == nil || !strings.Contains(err.Error(), test.want) {
				t.Fatalf("expected error containing %q, got %v", test.want, err)
			}
		})
	}
}

func TestRenameConsistencyPairKeepsBaseCEAtZeroWeightAndAddsTwoContextGradients(t *testing.T) {
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	rows := []dataset.DialogExample{
		{ID: "ab", Messages: []dataset.Message{{Role: "user", Content: "请根据已知信息回答。甲球比乙球大。甲球比乙球大吗？"}, {Role: "assistant", Content: "答案：是。"}}},
		{ID: "cd", Messages: []dataset.Message{{Role: "user", Content: "请根据已知信息回答。丙球比丁球大。丙球比丁球大吗？"}, {Role: "assistant", Content: "答案：是。"}}},
	}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：\n甲球乙球丙球丁球比大吗？请根据已知信息回答答案：是。")
	examples := make([]training.Example, len(rows))
	for i, row := range rows {
		ids, mask, err := dataset.EncodeDialog(tok, p, row)
		if err != nil {
			t.Fatal(err)
		}
		position, label, err := loss.DirectAnswerDecisionPosition(tok, ids, "是")
		if err != nil {
			t.Fatal(err)
		}
		examples[i] = training.Example{IDs: ids, Mask: mask, DecisionPos: position, DecisionID: label}
	}
	config := model.Config{VocabSize: tok.Size(), Context: 128, Dim: 4, Heads: 2, Layers: 1}
	plain, err := model.NewGPT(config, 23)
	if err != nil {
		t.Fatal(err)
	}
	plainBatch, err := training.NewBatchTrainer(plain, 1)
	if err != nil {
		t.Fatal(err)
	}
	plainLoss, err := plainBatch.Gradients(examples)
	if err != nil {
		t.Fatal(err)
	}
	zero, err := model.NewGPT(config, 23)
	if err != nil {
		t.Fatal(err)
	}
	zeroBatch, err := training.NewBatchTrainer(zero, 1)
	if err != nil {
		t.Fatal(err)
	}
	zeroLoss, err := zeroBatch.RenameConsistencyPairGradients(examples, 0)
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(plainLoss-zeroLoss) > 1e-12 {
		t.Fatalf("zero consistency weight changed base mean CE: plain=%g pair=%g", plainLoss, zeroLoss)
	}
	for i, parameter := range plain.Parameters {
		if math.Abs(parameter.Grad-zero.Parameters[i].Grad) > 1e-12 {
			t.Fatalf("zero consistency weight changed gradient[%d]: plain=%g pair=%g", i, parameter.Grad, zero.Parameters[i].Grad)
		}
	}

	regularized, err := model.NewGPT(config, 23)
	if err != nil {
		t.Fatal(err)
	}
	regularizedBatch, err := training.NewBatchTrainer(regularized, 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = regularizedBatch.RenameConsistencyPairGradients(examples, 0.1); err != nil {
		t.Fatal(err)
	}
	difference := 0.0
	for i, parameter := range regularized.Parameters {
		if !autograd.Finite(parameter.Grad) {
			t.Fatalf("regularized gradient[%d] is not finite", i)
		}
		difference += math.Abs(parameter.Grad - plain.Parameters[i].Grad)
	}
	if difference == 0 {
		t.Fatal("non-zero consistency weight did not backpropagate through the paired contexts")
	}
}
