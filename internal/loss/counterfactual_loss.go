package loss

import (
	"fmt"
	"tinygpt/internal/autograd"
	"tinygpt/internal/tokenizer"
)

// CounterfactualRankingLoss makes the correct answer token more likely in
// its own fact context than in the paired, same-question counterfactual.
// The class/answer labels are training metadata only; they are never read at
// inference time.
func CounterfactualRankingLoss(t *autograd.Tape, left, right []*autograd.Value, leftAnswer, rightAnswer int, margin float64) (*autograd.Value, error) {
	if len(left) < 2 || len(right) < 2 || leftAnswer < 0 || leftAnswer >= len(left) || rightAnswer < 0 || rightAnswer >= len(right) || leftAnswer == rightAnswer {
		return nil, fmt.Errorf("counterfactual ranking requires valid logits and different answer labels")
	}
	if !autograd.Finite(margin) || margin <= 0 {
		return nil, fmt.Errorf("counterfactual ranking margin must be finite and positive")
	}
	// log P(leftAnswer | left) - log P(leftAnswer | right)
	leftOwn := t.Scale(t.CrossEntropy(left, leftAnswer), -1)
	leftOther := t.Scale(t.CrossEntropy(right, leftAnswer), -1)
	leftDelta := t.Add(leftOwn, t.Scale(leftOther, -1))
	leftPenalty := Softplus(t, t.AddScalar(t.Scale(leftDelta, -1), margin))

	// Symmetric condition for the other answer under the counterfactual input.
	rightOwn := t.Scale(t.CrossEntropy(right, rightAnswer), -1)
	rightOther := t.Scale(t.CrossEntropy(left, rightAnswer), -1)
	rightDelta := t.Add(rightOwn, t.Scale(rightOther, -1))
	rightPenalty := Softplus(t, t.AddScalar(t.Scale(rightDelta, -1), margin))

	return t.Scale(t.Add(leftPenalty, rightPenalty), 0.5), nil
}

func Softplus(t *autograd.Tape, x *autograd.Value) *autograd.Value {
	if x.Data > 0 {
		return t.Add(x, t.Log(t.AddScalar(t.Exp(t.Scale(x, -1)), 1)))
	}
	return t.Log(t.AddScalar(t.Exp(x), 1))
}

func CounterfactualDecisionPosition(tok *tokenizer.Tokenizer, ids []int, answer string) (int, int, error) {
	marker, err := tok.Encode("；答案：")
	if err != nil {
		return 0, 0, err
	}
	if len(marker) == 0 || answer == "" {
		return 0, 0, fmt.Errorf("missing answer marker or label")
	}
	answerTokens, err := tok.Encode(string([]rune(answer)[0]))
	if err != nil || len(answerTokens) != 1 {
		return 0, 0, fmt.Errorf("answer label must begin with one tokenizer token")
	}
	markerStart := -1
	for i := 0; i+len(marker) <= len(ids); i++ {
		match := true
		for j := range marker {
			if ids[i+j] != marker[j] {
				match = false
				break
			}
		}
		if match {
			markerStart = i
		}
	}
	if markerStart < 0 {
		return 0, 0, fmt.Errorf("assistant answer marker not found")
	}
	answerIndex := markerStart + len(marker)
	if answerIndex >= len(ids) || ids[answerIndex] != answerTokens[0] {
		return 0, 0, fmt.Errorf("answer metadata does not match tokenized target")
	}
	return answerIndex - 1, answerTokens[0], nil
}
