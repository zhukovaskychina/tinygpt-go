// Package pointer implements the go-side BIO pointer readout exported from
// the joint PyTorch experiment. It reads the final LayerNorm hidden states and
// copies the predicted source span; it does not generate names.
package pointer

import (
	"encoding/json"
	"fmt"
	"os"

	"tinygpt/internal/autograd"
)

const (
	Hidden = 64
	Input  = 2 * Hidden
	Labels = 3
)

type Span [2]int

type Head struct {
	W1 [Hidden][Input]float64
	B1 [Hidden]float64
	W2 [Labels][Hidden]float64
	B2 [Labels]float64
}

type headFile struct {
	W1 [][]float64 `json:"w1"`
	B1 []float64   `json:"b1"`
	W2 [][]float64 `json:"w2"`
	B2 []float64   `json:"b2"`
}

func LoadHead(path string) (*Head, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var f headFile
	if err := json.Unmarshal(data, &f); err != nil {
		return nil, err
	}
	if len(f.W1) != Hidden || len(f.B1) != Hidden || len(f.W2) != Labels || len(f.B2) != Labels {
		return nil, fmt.Errorf("pointer head shape mismatch")
	}
	h := &Head{}
	for i := range h.W1 {
		if len(f.W1[i]) != Input {
			return nil, fmt.Errorf("pointer w1 row %d width %d", i, len(f.W1[i]))
		}
		copy(h.W1[i][:], f.W1[i])
	}
	copy(h.B1[:], f.B1)
	for i := range h.W2 {
		if len(f.W2[i]) != Hidden {
			return nil, fmt.Errorf("pointer w2 row %d width %d", i, len(f.W2[i]))
		}
		copy(h.W2[i][:], f.W2[i])
	}
	copy(h.B2[:], f.B2)
	return h, nil
}

// Predict returns per-token labels (O=0,B=1,I=2) for [start,end) and the
// decoded spans relative to start. q is the decision token index.
func (h *Head) Predict(hidden autograd.Matrix, q, start, end int) ([]int, []Span, error) {
	if q < 0 || q >= len(hidden) || start < 0 || end > len(hidden) || start > end {
		return nil, nil, fmt.Errorf("pointer index out of range: q=%d start=%d end=%d len=%d", q, start, end, len(hidden))
	}
	x := make([]float64, Input)
	labels := make([]int, end-start)
	for i := start; i < end; i++ {
		if len(hidden[i]) != Hidden || len(hidden[q]) != Hidden {
			return nil, nil, fmt.Errorf("hidden width is not %d", Hidden)
		}
		for j := 0; j < Hidden; j++ {
			x[j] = hidden[i][j].Data
			x[Hidden+j] = hidden[q][j].Data
		}
		var h1 [Hidden]float64
		for j := 0; j < Hidden; j++ {
			sum := h.B1[j]
			for k := 0; k < Input; k++ {
				sum += h.W1[j][k] * x[k]
			}
			if sum < 0 {
				sum = 0
			}
			h1[j] = sum
		}
		best := 0
		var bestScore float64
		for c := 0; c < Labels; c++ {
			sum := h.B2[c]
			for j := 0; j < Hidden; j++ {
				sum += h.W2[c][j] * h1[j]
			}
			if c == 0 || sum > bestScore {
				best, bestScore = c, sum
			}
		}
		labels[i-start] = best
	}
	return labels, Decode(labels), nil
}

func Decode(labels []int) []Span {
	var spans []Span
	start := -1
	for i, v := range labels {
		switch v {
		case 1: // B
			if start >= 0 {
				spans = append(spans, Span{start, i - 1})
			}
			start = i
		case 2: // I
			if start < 0 {
				start = i
			}
		default: // O
			if start >= 0 {
				spans = append(spans, Span{start, i - 1})
				start = -1
			}
		}
	}
	if start >= 0 {
		spans = append(spans, Span{start, len(labels) - 1})
	}
	return spans
}
