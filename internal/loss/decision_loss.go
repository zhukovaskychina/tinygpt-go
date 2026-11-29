package loss

import (
	"fmt"
	"strings"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/tokenizer"
)

// AnswerOnlyValueMask keeps the exact original teacher-forced sequence and
// weights, but selects only the semantic answer value for direct loss. The
// returned normalizer is the original full-target weight mass, so gradients at
// retained answer positions match the original objective exactly; context and
// all earlier activations remain in the autograd graph.
func AnswerOnlyValueMask(tok *tokenizer.Tokenizer, ids []int, mask []bool, weights []float64) ([]bool, float64, error) {
	if len(ids) != len(mask) || (weights != nil && len(weights) != len(ids)) {
		return nil, 0, fmt.Errorf("answer-only value mask length mismatch")
	}
	newline, ok := tok.SingleRuneID('\n')
	if !ok {
		return nil, 0, fmt.Errorf("answer-only value loss requires a direct dialog newline token")
	}
	normalizer := 0.0
	for i, selected := range mask {
		if !selected {
			continue
		}
		weight := 1.0
		if weights != nil {
			weight = weights[i]
		}
		if !autograd.Finite(weight) || weight <= 0 {
			return nil, 0, fmt.Errorf("invalid baseline loss weight at %d", i)
		}
		normalizer += weight
	}
	if !autograd.Finite(normalizer) || normalizer <= 0 {
		return nil, 0, fmt.Errorf("answer-only value loss has no baseline target mass")
	}
	valueMask := make([]bool, len(ids))
	segments := 0
	for i := 0; i < len(ids); {
		if !mask[i] || ids[i] == tokenizer.EOS || ids[i] == newline {
			i++
			continue
		}
		start := i
		for i < len(ids) && mask[i] && ids[i] != tokenizer.EOS && ids[i] != newline {
			i++
		}
		end := i
		text, err := tok.DecodeStrict(ids[start:end])
		if err != nil {
			return nil, 0, err
		}
		label, err := data.ParseDirectReasonAnswer(text)
		if err != nil || (label != "是" && label != "否" && label != "无法确定") {
			return nil, 0, fmt.Errorf("answer-only value loss requires one canonical direct three-class target")
		}
		prefix, err := tok.Encode("答案：")
		if err != nil {
			return nil, 0, err
		}
		labelIDs, err := tok.Encode(label)
		if err != nil || len(labelIDs) == 0 {
			return nil, 0, fmt.Errorf("cannot encode answer value %q", label)
		}
		if text != "答案："+label+"。" && text != "答案："+label+"." {
			return nil, 0, fmt.Errorf("answer-only value loss requires an exact direct answer field")
		}
		left, right := start+len(prefix), start+len(prefix)+len(labelIDs)
		if left < start || right > end {
			return nil, 0, fmt.Errorf("answer value outside supervised target")
		}
		decoded, err := tok.DecodeStrict(ids[left:right])
		if err != nil || decoded != label {
			return nil, 0, fmt.Errorf("answer value token span mismatch")
		}
		for pos := left; pos < right; pos++ {
			if !mask[pos] {
				return nil, 0, fmt.Errorf("answer value contains unsupervised token")
			}
			valueMask[pos] = true
		}
		segments++
	}
	if segments != 1 {
		return nil, 0, fmt.Errorf("answer-only value loss requires exactly one assistant answer, got %d", segments)
	}
	return valueMask, normalizer, nil
}

// Training only. Give the first class decision a fixed fraction of each
// example's loss, regardless of label length. Remaining supervised characters
// (including formatting/stops) share the remaining fraction. No runtime routing.
func DecisionWeights(tok *tokenizer.Tokenizer, ids []int, mask []bool, share float64) ([]float64, error) {
	if !autograd.Finite(share) || share <= 0 || share >= 1 || len(ids) != len(mask) {
		return nil, fmt.Errorf("decision loss share must be in (0,1) and mask must match")
	}
	for _, initial := range []rune{'是', '否', '无'} {
		if _, ok := tok.SingleRuneID(initial); !ok {
			return nil, fmt.Errorf("decision loss requires direct character tokens for class initials")
		}
	}
	newline, ok := tok.SingleRuneID('\n')
	if !ok {
		return nil, fmt.Errorf("decision loss needs dialog newline")
	}
	var decisions []int
	count := 0
	for _, selected := range mask {
		if selected {
			count++
		}
	}
	for i := 0; i < len(ids); i++ {
		if !mask[i] || ids[i] == tokenizer.EOS || ids[i] == newline {
			continue
		}
		start := i
		for i < len(ids) && mask[i] && ids[i] != tokenizer.EOS && ids[i] != newline {
			i++
		}
		text, err := tok.DecodeStrict(ids[start:i])
		if err != nil {
			return nil, err
		}
		var label string
		if strings.HasPrefix(text, "答案：") {
			label, err = data.ParseDirectReasonAnswer(text)
		} else {
			label, err = data.ParseReasonAnswer(text)
		}
		if err != nil || (label != "是" && label != "否" && label != "无法确定") {
			return nil, fmt.Errorf("decision loss requires a canonical three-class assistant answer")
		}
		at := strings.Index(text, "答案：") + len("答案：")
		suffix := text[at:]
		if suffix != label && suffix != label+"。" && suffix != label+"." {
			return nil, fmt.Errorf("decision loss requires an exact unpadded class field")
		}
		prefix, err := tok.Encode(text[:at])
		if err != nil {
			return nil, err
		}
		position := start + len(prefix)
		if position >= i || !mask[position] {
			return nil, fmt.Errorf("decision outside supervised answer")
		}
		expected, _ := tok.SingleRuneID([]rune(label)[0])
		if ids[position] != expected {
			return nil, fmt.Errorf("decision token is not class initial")
		}
		decisions = append(decisions, position)
	}
	if len(decisions) == 0 || count <= len(decisions) {
		return nil, fmt.Errorf("no class decision or continuation targets")
	}
	weights := make([]float64, len(ids))
	for i := range weights {
		weights[i] = 1
	}
	weight := share * float64(count-len(decisions)) / (float64(len(decisions)) * (1 - share))
	if !autograd.Finite(weight) || weight <= 0 {
		return nil, fmt.Errorf("invalid decision weight")
	}
	for _, position := range decisions {
		weights[position] = weight
	}
	return weights, nil
}
