package main

import (
	"fmt"
	"math"
)

// Inference uses the same equations without a backward graph. Causality lets us
// retain each layer's past K/V; no past token changes when a new token arrives.
type kvLayer struct{ keys, values [][]float64 }
type decoderState struct {
	model    *GPT
	layers   []kvLayer
	position int
}

func newDecoder(m *GPT) *decoderState {
	return &decoderState{model: m, layers: make([]kvLayer, len(m.blocks))}
}

func inferLinear(x []float64, w matrix) []float64 {
	y := make([]float64, len(w[0]))
	for j := range y {
		for i, a := range x {
			y[j] += a * w[i][j].Data
		}
	}
	return y
}
func inferNorm(x []float64, gamma, beta []*Value) []float64 {
	mean := 0.0
	for _, a := range x {
		mean += a
	}
	mean /= float64(len(x))
	variance := 0.0
	for _, a := range x {
		v := a - mean
		variance += v * v
	}
	variance /= float64(len(x))
	inv := 1 / math.Sqrt(variance+1e-5)
	y := make([]float64, len(x))
	for i, a := range x {
		y[i] = (a-mean)*inv*gamma[i].Data + beta[i].Data
	}
	return y
}
func (s *decoderState) next(id int) ([]float64, error) {
	m := s.model
	c := m.Config
	if id < 0 || id >= c.VocabSize || s.position >= c.Context {
		return nil, fmt.Errorf("invalid inference token/position")
	}
	x := make([]float64, c.Dim)
	for i := range x {
		x[i] = m.token[id][i].Data
		if !c.ALiBi {
			x[i] += m.position[s.position][i].Data
		}
	}
	var slopes []float64
	if c.ALiBi {
		slopes = alibiSlopes(c.Heads)
	}
	for layer, b := range m.blocks {
		normal := inferNorm(x, b.gamma1, b.beta1)
		q, k, v := inferLinear(normal, b.q), inferLinear(normal, b.k), inferLinear(normal, b.v)
		cache := &s.layers[layer]
		cache.keys = append(cache.keys, k)
		cache.values = append(cache.values, v)
		combined := make([]float64, c.Dim)
		width := c.Dim / c.Heads
		scale := 1 / math.Sqrt(float64(width))
		for h := 0; h < c.Heads; h++ {
			start := h * width
			prob := make([]float64, len(cache.keys))
			max := math.Inf(-1)
			for j, key := range cache.keys {
				score := 0.0
				for channel := start; channel < start+width; channel++ {
					score += q[channel] * key[channel]
				}
				prob[j] = score * scale
				if slopes != nil {
					prob[j] -= slopes[h] * float64(s.position-j)
				}
				max = math.Max(max, prob[j])
			}
			total := 0.0
			for j := range prob {
				prob[j] = math.Exp(prob[j] - max)
				total += prob[j]
			}
			for j := range prob {
				prob[j] /= total
				for channel := start; channel < start+width; channel++ {
					combined[channel] += prob[j] * cache.values[j][channel]
				}
			}
		}
		attention := inferLinear(combined, b.out)
		for i := range x {
			x[i] += attention[i]
		}
		hidden := inferLinear(inferNorm(x, b.gamma2, b.beta2), b.fc)
		for i := range hidden {
			if c.GELU {
				hidden[i] *= geluCDF(hidden[i])
			} else if hidden[i] <= 0 {
				hidden[i] = 0
			}
		}
		ffn := inferLinear(hidden, b.proj)
		for i := range x {
			x[i] += ffn[i]
		}
	}
	s.position++
	return inferLinear(inferNorm(x, m.finalGamma, m.finalBeta), m.head), nil
}
