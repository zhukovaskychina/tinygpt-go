package loss

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/tokenizer"
)

func TestCounterfactualRankingLossGradientMatchesFiniteDifference(t *testing.T) {
	values := []float64{0.3, -0.2, 0.1, -0.4, 0.2, 0.5}
	evaluate := func(input []float64, backward bool) (float64, []float64) {
		tape := &autograd.Tape{}
		left := make([]*autograd.Value, 3)
		right := make([]*autograd.Value, 3)
		for i := 0; i < 3; i++ {
			left[i] = &autograd.Value{Data: input[i]}
			right[i] = &autograd.Value{Data: input[i+3]}
		}
		loss, err := CounterfactualRankingLoss(tape, left, right, 0, 1, 1)
		if err != nil {
			t.Fatal(err)
		}
		if !backward {
			return loss.Data, nil
		}
		tape.Backward(loss)
		gradients := make([]float64, 0, len(values))
		for _, value := range append(left, right...) {
			gradients = append(gradients, value.Grad)
		}
		return loss.Data, gradients
	}
	_, analytic := evaluate(values, true)
	epsilon := 1e-6
	for i := range values {
		plus, minus := append([]float64(nil), values...), append([]float64(nil), values...)
		plus[i] += epsilon
		minus[i] -= epsilon
		lp, _ := evaluate(plus, false)
		lm, _ := evaluate(minus, false)
		numeric := (lp - lm) / (2 * epsilon)
		if math.Abs(analytic[i]-numeric) > 1e-6 {
			t.Fatalf("gradient[%d]=%.9g numerical=%.9g", i, analytic[i], numeric)
		}
	}
}

func TestCounterfactualRankingLossRewardsFactDependentAnswerOrdering(t *testing.T) {
	makeLoss := func(values []float64) float64 {
		tape := &autograd.Tape{}
		left, right := make([]*autograd.Value, 3), make([]*autograd.Value, 3)
		for i := 0; i < 3; i++ {
			left[i], right[i] = &autograd.Value{Data: values[i]}, &autograd.Value{Data: values[i+3]}
		}
		loss, err := CounterfactualRankingLoss(tape, left, right, 0, 1, 1)
		if err != nil {
			t.Fatal(err)
		}
		return loss.Data
	}
	uninformative := makeLoss([]float64{0, 0, -5, 0, 0, -5})
	separated := makeLoss([]float64{3, 0, -5, 0, 3, -5})
	if !(separated < uninformative) {
		t.Fatalf("fact-dependent answer ordering should reduce loss: uninformative=%g separated=%g", uninformative, separated)
	}
}

func TestCounterfactualDecisionPositionFindsFinalAnswerToken(t *testing.T) {
	p := data.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "家长"}
	row := data.DialogExample{Messages: []data.Message{
		{Role: "user", Content: "纸盒比球大吗？"},
		{Role: "assistant", Content: "推导：根据已知信息判断；答案：无法确定。"},
	}}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：纸盒比球大吗？推导：根据已知信息判断；答案：无法确定。\n是是否无法确定")
	ids, _, err := data.EncodeDialog(tok, p, row)
	if err != nil {
		t.Fatal(err)
	}
	position, answerID, err := CounterfactualDecisionPosition(tok, ids, "无法确定")
	if err != nil {
		t.Fatal(err)
	}
	expectedID, err := tok.Encode("无")
	if err != nil {
		t.Fatal(err)
	}
	if len(expectedID) != 1 || ids[position+1] != expectedID[0] || answerID != expectedID[0] {
		t.Fatalf("position=%d answerID=%d expectedID=%v", position, answerID, expectedID)
	}
	if _, _, err = CounterfactualDecisionPosition(tok, ids, "是"); err == nil {
		t.Fatal("expected mismatch between metadata label and tokenized target")
	}
}
