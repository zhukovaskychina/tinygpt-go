package loss

import (
	"fmt"
	"strings"
	"tinygpt/internal/data"
	"tinygpt/internal/tokenizer"
)

// BalancedFinalLabelSpanWeights gives the complete class label a fixed total
// loss mass of one, independent of how many tokenizer IDs spell that label.
// It is training-only and changes only canonical proof targets.
func BalancedFinalLabelSpanWeights(tok *tokenizer.Tokenizer, ids []int, mask []bool) ([]float64, error) {
	if len(ids) != len(mask) {
		return nil, fmt.Errorf("balanced answer-label mask length mismatch")
	}
	markerText := "；答案："
	newline, ok := tok.SingleRuneID('\n')
	if !ok {
		return nil, fmt.Errorf("balanced answer-label loss requires a direct newline token")
	}
	weights := make([]float64, len(ids))
	for i := range weights {
		weights[i] = 1
	}
	spans := 0
	for i := 0; i < len(ids); {
		if !mask[i] || ids[i] == tokenizer.EOS || ids[i] == newline {
			i++
			continue
		}
		segmentStart := i
		for i < len(ids) && mask[i] && ids[i] != tokenizer.EOS && ids[i] != newline {
			i++
		}
		segmentEnd := i
		segment, err := tok.DecodeStrict(ids[segmentStart:segmentEnd])
		if err != nil {
			return nil, err
		}
		if !strings.Contains(segment, markerText) {
			continue
		}
		if strings.Count(segment, markerText) != 1 || !strings.HasPrefix(segment, "推导：") {
			return nil, fmt.Errorf("balanced answer-label loss requires one canonical proof answer field")
		}
		label, err := data.ParseReasonAnswer(segment)
		if err != nil || (label != "是" && label != "否" && label != "无法确定") {
			return nil, fmt.Errorf("balanced answer-label loss requires a canonical three-class answer")
		}
		markerAt := strings.Index(segment, markerText)
		classStartByte := markerAt + len(markerText)
		if segment[classStartByte:] != label+"。" && segment[classStartByte:] != label+"." {
			return nil, fmt.Errorf("balanced answer-label loss requires an unpadded final answer")
		}
		prefixIDs, err := tok.Encode(segment[:classStartByte])
		if err != nil {
			return nil, err
		}
		labelIDs, err := tok.Encode(label)
		if err != nil || len(labelIDs) == 0 {
			return nil, fmt.Errorf("cannot tokenize answer label %q", label)
		}
		start := segmentStart + len(prefixIDs)
		end := start + len(labelIDs)
		if start < segmentStart || end > segmentEnd {
			return nil, fmt.Errorf("answer label is outside its supervised assistant target")
		}
		decoded, err := tok.DecodeStrict(ids[start:end])
		if err != nil || decoded != label {
			return nil, fmt.Errorf("answer label token span does not match %q", label)
		}
		for pos := start; pos < end; pos++ {
			if !mask[pos] {
				return nil, fmt.Errorf("answer label contains an unsupervised token")
			}
			weights[pos] = 1 / float64(len(labelIDs))
		}
		spans++
	}
	if spans == 0 {
		return nil, fmt.Errorf("balanced answer-label loss requires at least one canonical proof target")
	}
	return weights, nil
}
