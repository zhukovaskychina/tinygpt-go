package loss

import (
	"fmt"
	"strings"
	"tinygpt/internal/data"
	"tinygpt/internal/tokenizer"
)

const BalancedTraceProfile = "balanced-v1"

// Training only: allocate loss to the contents of gold trace fields. This
// reads assistant targets, never solves the user's problem or changes answers.
// Inference and all existing objectives remain independent of this profile.
func TraceWeights(tok *tokenizer.Tokenizer, ids []int, mask []bool) ([]float64, error) {
	if len(ids) != len(mask) {
		return nil, fmt.Errorf("trace loss mask length mismatch")
	}
	newline, ok := tok.SingleRuneID('\n')
	if !ok {
		return nil, fmt.Errorf("trace loss needs direct dialog newline")
	}
	for _, code := range []rune{'是', '否', '无'} {
		if _, ok := tok.SingleRuneID(code); !ok {
			return nil, fmt.Errorf("trace loss needs direct comparison/class code tokens")
		}
	}
	type span struct {
		start, end int
		mass       float64
	}
	var spans []span
	turns := 0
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
		markers := []string{"推导：", "，问地：", "，比：", "，否定：", "；答案："}
		positions := make([]int, len(markers))
		for k, marker := range markers {
			positions[k] = strings.Index(text, marker)
			if strings.Count(text, marker) != 1 || (k == 0 && positions[k] != 0) || (k > 0 && positions[k] <= positions[k-1]+len(markers[k-1])) {
				return nil, fmt.Errorf("trace loss requires unique ordered nonempty fields")
			}
		}
		label, err := data.ParseReasonAnswer(text)
		classStart := positions[4] + len(markers[4])
		if err != nil || (label != "是" && label != "否" && label != "无法确定") || text[classStart:] != label+"。" {
			return nil, fmt.Errorf("trace loss requires exact canonical final class")
		}
		contents := make([]string, 5)
		for k := 0; k < 4; k++ {
			contents[k] = text[positions[k]+len(markers[k]) : positions[k+1]]
		}
		contents[4] = string([]rune(label)[0])
		if strings.TrimSpace(contents[0]) == "" || strings.TrimSpace(contents[1]) == "" || (contents[2] != "是" && contents[2] != "否" && contents[2] != "无") || (contents[3] != "是" && contents[3] != "否") {
			return nil, fmt.Errorf("trace loss has empty content or invalid comparison/negation code")
		}
		masses := [...]float64{.25, .15, .20, .15, .15}
		for k, content := range contents {
			prefix, err := tok.Encode(text[:positions[k]+len(markers[k])])
			if err != nil {
				return nil, err
			}
			part, err := tok.Encode(content)
			if err != nil {
				return nil, err
			}
			decoded, err := tok.DecodeStrict(part)
			if err != nil || decoded != content || len(part) == 0 {
				return nil, fmt.Errorf("trace loss field is not losslessly tokenized")
			}
			left, right := start+len(prefix), start+len(prefix)+len(part)
			if left < start || right > i {
				return nil, fmt.Errorf("trace loss field outside assistant target")
			}
			spans = append(spans, span{left, right, masses[k]})
		}
		turns++
	}
	if turns == 0 {
		return nil, fmt.Errorf("trace loss needs canonical assistant targets")
	}
	weights := make([]float64, len(ids))
	semantic := make([]bool, len(ids))
	for i := range weights {
		weights[i] = 1
	}
	for _, part := range spans {
		for i := part.start; i < part.end; i++ {
			if !mask[i] || semantic[i] {
				return nil, fmt.Errorf("trace loss overlapping or unsupervised field")
			}
			semantic[i] = true
			weights[i] = part.mass / (float64(turns) * float64(part.end-part.start))
		}
	}
	formatCount := 0
	for i, selected := range mask {
		if selected && !semantic[i] {
			formatCount++
		}
	}
	if formatCount == 0 {
		return nil, fmt.Errorf("trace loss needs supervised formatting/stops")
	}
	for i, selected := range mask {
		if selected && !semantic[i] {
			weights[i] = .1 / float64(formatCount)
		}
	}
	return weights, nil
}
