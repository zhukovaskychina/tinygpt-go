package model

import (
	"fmt"
	"math"
	"slices"
	"tinygpt/internal/autograd"
)

// Inference uses the same equations without a backward graph. Causality lets us
// retain each layer's past K/V; no past token changes when a new token arrives.
type kvLayer struct{ keys, values [][]float64 }
type Decoder struct {
	model    *GPT
	layers   []kvLayer
	position int
}

func NewDecoder(m *GPT) *Decoder {
	return &Decoder{model: m, layers: make([]kvLayer, len(m.Blocks))}
}

func inferLinear(x []float64, w autograd.Matrix) []float64 {
	y := make([]float64, len(w[0]))
	for j := range y {
		for i, a := range x {
			y[j] += a * w[i][j].Data
		}
	}
	return y
}
func inferNorm(x []float64, gamma, beta []*autograd.Value) []float64 {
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
func (s *Decoder) Next(id int) ([]float64, error) {
	return s.next(id, nil)
}

func (s *Decoder) next(id int, trace *TokenTrace) ([]float64, error) {
	m := s.model
	c := m.Config
	if id < 0 || id >= c.VocabSize || s.position >= c.Context {
		return nil, fmt.Errorf("invalid inference token/position")
	}
	x := make([]float64, c.Dim)
	for i := range x {
		x[i] = m.Token[id][i].Data
		if !c.ALiBi {
			x[i] += m.Position[s.position][i].Data
		}
	}
	var slopes []float64
	if trace != nil {
		trace.Position = s.position
		trace.Embedding = slices.Clone(x)
		trace.Blocks = make([]BlockTrace, len(m.Blocks))
	}
	if c.ALiBi {
		slopes = ALiBiSlopes(c.Heads)
	}
	for layer, b := range m.Blocks {
		var snapshot *BlockTrace
		if trace != nil {
			snapshot = &trace.Blocks[layer]
			snapshot.Input = slices.Clone(x)
			snapshot.Attention = make([][]float64, c.Heads)
		}
		normal := inferNorm(x, b.Gamma1, b.Beta1)
		q, k, v := inferLinear(normal, b.Q), inferLinear(normal, b.K), inferLinear(normal, b.V)
		if snapshot != nil {
			snapshot.Normalized, snapshot.Q, snapshot.K, snapshot.V = slices.Clone(normal), slices.Clone(q), slices.Clone(k), slices.Clone(v)
		}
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
			if snapshot != nil {
				snapshot.Attention[h] = slices.Clone(prob)
			}
		}
		attention := inferLinear(combined, b.Out)
		for i := range x {
			x[i] += attention[i]
		}
		ffnNorm := inferNorm(x, b.Gamma2, b.Beta2)
		hidden := inferLinear(ffnNorm, b.FC)
		if snapshot != nil {
			snapshot.Combined, snapshot.AttentionProjected = slices.Clone(combined), slices.Clone(attention)
			snapshot.AfterAttention, snapshot.FFNNorm = slices.Clone(x), slices.Clone(ffnNorm)
			snapshot.FFNPreActivation = slices.Clone(hidden)
		}
		for i := range hidden {
			if c.GELU {
				hidden[i] *= autograd.GeluCDF(hidden[i])
			} else if hidden[i] <= 0 {
				hidden[i] = 0
			}
		}
		ffn := inferLinear(hidden, b.Proj)
		for i := range x {
			x[i] += ffn[i]
		}
		if snapshot != nil {
			snapshot.FFNActivated, snapshot.FFNProjected, snapshot.Output = slices.Clone(hidden), slices.Clone(ffn), slices.Clone(x)
		}
	}
	s.position++
	final := inferNorm(x, m.FinalGamma, m.FinalBeta)
	if trace != nil {
		trace.FinalNorm = slices.Clone(final)
	}
	return inferLinear(final, m.Head), nil
}
