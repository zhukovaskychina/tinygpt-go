package model

import (
	"fmt"
	"math"
	"runtime"
	"slices"
	"sync"
	"tinygpt/internal/autograd"
)

// Inference uses the same equations without a backward graph. Causality lets us
// retain each layer's past K/V; no past token changes when a new token arrives.
type kvLayer struct{ keys, values [][]float64 }
type Decoder struct {
	model    *GPT
	layers   []kvLayer
	position int
	tokens   []int
}

func NewDecoder(m *GPT) *Decoder {
	return &Decoder{model: m, layers: make([]kvLayer, len(m.Blocks))}
}

// Clone copies the KV cache so a request can continue from a shared prefix.
func (s *Decoder) Clone() *Decoder {
	clone := &Decoder{model: s.model, position: s.position, tokens: slices.Clone(s.tokens), layers: make([]kvLayer, len(s.layers))}
	for i, layer := range s.layers {
		clone.layers[i].keys = cloneRows(layer.keys)
		clone.layers[i].values = cloneRows(layer.values)
	}
	return clone
}

func (s *Decoder) Tokens() []int { return s.tokens }

func cloneRows(rows [][]float64) [][]float64 {
	out := make([][]float64, len(rows))
	for i, row := range rows {
		out[i] = slices.Clone(row)
	}
	return out
}

const parallelLinearMin = 1 << 18

// flatMatrix is a row-major []float64 copy of a weight matrix. The teaching
// graph stores one *Value per weight, so the decoder paid a pointer chase and a
// scattered cache line per multiply; the flat copy keeps the same accumulation
// order, which makes its output identical for a given input.
type flatMatrix struct {
	out int
	w   []float64
}

func flattenMatrix(m autograd.Matrix) *flatMatrix {
	if len(m) == 0 || len(m[0]) == 0 {
		return &flatMatrix{}
	}
	out := len(m[0])
	w := make([]float64, len(m)*out)
	for i, row := range m {
		base := i * out
		for j, v := range row {
			w[base+j] = v.Data
		}
	}
	return &flatMatrix{out: out, w: w}
}

func (f *flatMatrix) apply(x []float64) []float64 {
	y := make([]float64, f.out)
	procs := runtime.GOMAXPROCS(0)
	if procs < 2 || f.out*len(x) < parallelLinearMin {
		applyRange(x, f.w, f.out, y, 0, f.out)
		return y
	}
	chunk := (f.out + procs - 1) / procs
	var wg sync.WaitGroup
	for start := 0; start < f.out; start += chunk {
		end := start + chunk
		if end > f.out {
			end = f.out
		}
		wg.Add(1)
		go func(start, end int) {
			defer wg.Done()
			applyRange(x, f.w, f.out, y, start, end)
		}(start, end)
	}
	wg.Wait()
	return y
}

func applyRange(x, w []float64, stride int, y []float64, start, end int) {
	dst := y[start:end]
	for i, a := range x {
		if a == 0 {
			continue
		}
		row := w[i*stride+start : i*stride+end]
		for j, weight := range row {
			dst[j] += a * weight
		}
	}
}

type inferBlock struct{ q, k, v, out, fc, proj *flatMatrix }

type inferWeights struct {
	head   *flatMatrix
	blocks []inferBlock
}

// ResetInferenceWeights drops the flat snapshot after the weights change, so the
// next decoder sees the new values. Callers must not decode concurrently.
func (m *GPT) ResetInferenceWeights() {
	m.inferOnce = sync.Once{}
	m.inferW = nil
}

// inferenceWeights builds the flat copy once per model. Like the KV cache it
// assumes weights do not change while a decoder is in use.
func (m *GPT) inferenceWeights() *inferWeights {
	m.inferOnce.Do(func() {
		iw := &inferWeights{
			head:   flattenMatrix(m.Head),
			blocks: make([]inferBlock, len(m.Blocks)),
		}
		for i, b := range m.Blocks {
			iw.blocks[i] = inferBlock{
				q: flattenMatrix(b.Q), k: flattenMatrix(b.K), v: flattenMatrix(b.V),
				out: flattenMatrix(b.Out), fc: flattenMatrix(b.FC), proj: flattenMatrix(b.Proj),
			}
		}
		m.inferW = iw
	})
	return m.inferW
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
	iw := m.inferenceWeights()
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
		w := &iw.blocks[layer]
		q, k, v := w.q.apply(normal), w.k.apply(normal), w.v.apply(normal)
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
		attention := w.out.apply(combined)
		for i := range x {
			x[i] += attention[i]
		}
		ffnNorm := inferNorm(x, b.Gamma2, b.Beta2)
		hidden := w.fc.apply(ffnNorm)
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
		ffn := w.proj.apply(hidden)
		for i := range x {
			x[i] += ffn[i]
		}
		if snapshot != nil {
			snapshot.FFNActivated, snapshot.FFNProjected, snapshot.Output = slices.Clone(hidden), slices.Clone(ffn), slices.Clone(x)
		}
	}
	s.position++
	s.tokens = append(s.tokens, id)
	final := inferNorm(x, m.FinalGamma, m.FinalBeta)
	if trace != nil {
		trace.FinalNorm = slices.Clone(final)
	}
	return iw.head.apply(final), nil
}
