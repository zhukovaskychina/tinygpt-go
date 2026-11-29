package main

import (
	"fmt"
	"strings"
)

// Training only. Give the first class decision a fixed fraction of each
// example's loss, regardless of label length. Remaining supervised characters
// (including formatting/stops) share the remaining fraction. No runtime routing.
func decisionWeights(tok *Tokenizer, ids []int, mask []bool, share float64) ([]float64, error) {
	if !finite(share) || share <= 0 || share >= 1 || len(ids) != len(mask) {
		return nil, fmt.Errorf("decision loss share must be in (0,1) and mask must match")
	}
	for _, initial := range []rune{'是', '否', '无'} {
		if _, ok := tok.singleRuneID(initial); !ok {
			return nil, fmt.Errorf("decision loss requires direct character tokens for class initials")
		}
	}
	newline, ok := tok.singleRuneID('\n')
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
		if !mask[i] || ids[i] == EOS || ids[i] == newline {
			continue
		}
		start := i
		for i < len(ids) && mask[i] && ids[i] != EOS && ids[i] != newline {
			i++
		}
		text, err := tok.DecodeStrict(ids[start:i])
		if err != nil {
			return nil, err
		}
		var label string
		if strings.HasPrefix(text, "答案：") {
			label, err = parseDirectReasonAnswer(text)
		} else {
			label, err = parseReasonAnswer(text)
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
		expected, _ := tok.singleRuneID([]rune(label)[0])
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
	if !finite(weight) || weight <= 0 {
		return nil, fmt.Errorf("invalid decision weight")
	}
	for _, position := range decisions {
		weights[position] = weight
	}
	return weights, nil
}
