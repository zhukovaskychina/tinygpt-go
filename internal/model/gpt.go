package model

import (
	"fmt"
	"math"
	"math/bits"
	"math/rand"
	"sync"
	"tinygpt/internal/autograd"
	"tinygpt/internal/optim"
)

type Config struct {
	VocabSize int  `json:"vocab_size"`
	Context   int  `json:"context"`
	Dim       int  `json:"dim"`
	Heads     int  `json:"heads"`
	Layers    int  `json:"layers"`
	Fused     bool `json:"fused,omitempty"`
	ALiBi     bool `json:"alibi,omitempty"`
	GELU      bool `json:"gelu,omitempty"`
}

// MaxContext bounds accepted checkpoints before allocating model memory.
const MaxContext = 8192

type Block struct {
	Q, K, V, Out                 autograd.Matrix
	FC, Proj                     autograd.Matrix
	Gamma1, Beta1, Gamma2, Beta2 []*autograd.Value
}

type GPT struct {
	Config                Config
	Parameters            []*autograd.Value
	Token, Position, Head autograd.Matrix
	Blocks                []Block
	FinalGamma, FinalBeta []*autograd.Value

	// inferOnce/inferW hold a flat row-major copy of the weight matrices used by
	// the inference decoder (see inference.go). Built on first use; never mutated
	// after training finishes so it cannot drift from the gradients' weights.
	inferOnce sync.Once
	inferW    *inferWeights
}

// parameterCount 检查正维度及整数溢出；checkpoint 在分配内存之前复用此检查。
func (c Config) ParameterCount() (int, error) {
	if c.VocabSize < 3 || c.Context < 1 || c.Context > MaxContext || c.Dim < 2 || c.Heads < 1 || c.Layers < 1 || c.Dim%c.Heads != 0 {
		return 0, fmt.Errorf("invalid config: vocab>=3, context in [1,%d], dim>=2, heads>=1, layers>=1, and dim%%heads=0 required", MaxContext)
	}
	total := uint64(0)
	for _, factors := range [][]int{{2, c.VocabSize, c.Dim}, {c.Context, c.Dim}, {12, c.Layers, c.Dim, c.Dim}, {4, c.Layers, c.Dim}, {2, c.Dim}} {
		term := uint64(1)
		for _, factor := range factors {
			hi, lo := bits.Mul64(term, uint64(factor))
			if hi != 0 {
				return 0, fmt.Errorf("model parameter count overflows")
			}
			term = lo
		}
		sum, carry := bits.Add64(total, term, 0)
		if carry != 0 || sum > uint64(^uint(0)>>1) {
			return 0, fmt.Errorf("model parameter count overflows")
		}
		total = sum
	}
	return int(total), nil
}

func NewGPT(c Config, seed int64) (*GPT, error) {
	if _, err := c.ParameterCount(); err != nil {
		return nil, err
	}
	m := &GPT{Config: c}
	rng := rand.New(rand.NewSource(seed))
	// 所有参数都登记到 Parameters，供清零梯度、Adam 和 checkpoint 使用。
	alloc := func(rows, cols int, mean, std float64) autograd.Matrix {
		w := make(autograd.Matrix, rows)
		for i := range w {
			w[i] = make([]*autograd.Value, cols)
			for j := range w[i] {
				w[i][j] = &autograd.Value{Data: mean + std*rng.NormFloat64()}
				m.Parameters = append(m.Parameters, w[i][j])
			}
		}
		return w
	}
	d := c.Dim
	m.Token, m.Position = alloc(c.VocabSize, d, 0, .08), alloc(c.Context, d, 0, .08)
	for i := 0; i < c.Layers; i++ {
		m.Blocks = append(m.Blocks, Block{
			Q: alloc(d, d, 0, .08), K: alloc(d, d, 0, .08), V: alloc(d, d, 0, .08), Out: alloc(d, d, 0, .08),
			FC: alloc(d, 4*d, 0, .08), Proj: alloc(4*d, d, 0, .08),
			Gamma1: alloc(1, d, 1, 0)[0], Beta1: alloc(1, d, 0, 0)[0],
			Gamma2: alloc(1, d, 1, 0)[0], Beta2: alloc(1, d, 0, 0)[0],
		})
	}
	m.FinalGamma, m.FinalBeta = alloc(1, d, 1, 0)[0], alloc(1, d, 0, 0)[0]
	m.Head = alloc(d, c.VocabSize, 0, .08)
	return m, nil
}

func (m *GPT) ZeroGrad() {
	for _, p := range m.Parameters {
		p.Grad = 0
	}
}

// Forward: [T] token IDs -> [T,V] logits。教学版一次处理一条序列，无 padding。
func (m *GPT) Forward(t *autograd.Tape, ids []int) (autograd.Matrix, error) {
	return m.forward(t, ids, nil)
}

// ForwardMasked 仍计算全部上下文，只在监督位置计算词表投影，减少对话训练开销。
func (m *GPT) ForwardMasked(t *autograd.Tape, ids []int, mask []bool) (autograd.Matrix, error) {
	if len(mask) != len(ids) {
		return nil, fmt.Errorf("prediction mask length mismatch")
	}
	return m.forward(t, ids, mask)
}

// Hidden returns the final LayerNorm hidden state for each token, without the
// vocabulary projection. It is the readout input for the pointer head.
func (m *GPT) Hidden(ids []int) (autograd.Matrix, error) {
	t := &autograd.Tape{}
	c := m.Config
	t.Fused = c.Fused
	if len(ids) == 0 || len(ids) > c.Context {
		return nil, fmt.Errorf("input length must be in [1,%d]", c.Context)
	}
	x := make(autograd.Matrix, len(ids))
	for pos, id := range ids {
		if id < 0 || id >= c.VocabSize {
			return nil, fmt.Errorf("token ID %d outside vocabulary", id)
		}
		if c.ALiBi {
			x[pos] = m.Token[id]
		} else {
			x[pos] = autograd.AddVectors(t, m.Token[id], m.Position[pos])
		}
	}
	var slopes []float64
	if c.ALiBi {
		slopes = ALiBiSlopes(c.Heads)
	}
	for _, b := range m.Blocks {
		q, k, v := make(autograd.Matrix, len(ids)), make(autograd.Matrix, len(ids)), make(autograd.Matrix, len(ids))
		for pos := range x {
			normalized := autograd.LayerNorm(t, x[pos], b.Gamma1, b.Beta1)
			q[pos], k[pos], v[pos] = autograd.Linear(t, normalized, b.Q), autograd.Linear(t, normalized, b.K), autograd.Linear(t, normalized, b.V)
		}
		width := c.Dim / c.Heads
		var fusedContext autograd.Matrix
		if t.Fused {
			fusedContext = autograd.FusedCausalAttention(t, q, k, v, c.Heads, slopes)
		}
		for pos := range x {
			combined := make([]*autograd.Value, c.Dim)
			if t.Fused {
				combined = fusedContext[pos]
			} else {
				for h := 0; h < c.Heads; h++ {
					start, end := h*width, (h+1)*width
					scores := make([]*autograd.Value, pos+1)
					for j := range scores {
						scores[j] = t.Scale(t.Dot(q[pos][start:end], k[j][start:end]), 1/math.Sqrt(float64(width)))
						if slopes != nil {
							scores[j] = t.Add(scores[j], &autograd.Value{Data: -slopes[h] * float64(pos-j)})
						}
					}
					attention := t.Softmax(scores)
					for channel := start; channel < end; channel++ {
						sum := &autograd.Value{}
						for j, weight := range attention {
							sum = t.Add(sum, t.Mul(weight, v[j][channel]))
						}
						combined[channel] = sum
					}
				}
			}
			x[pos] = autograd.AddVectors(t, x[pos], autograd.Linear(t, combined, b.Out))
			hidden := autograd.Linear(t, autograd.LayerNorm(t, x[pos], b.Gamma2, b.Beta2), b.FC)
			activated := make([]*autograd.Value, len(hidden))
			for i := range hidden {
				if c.GELU {
					activated[i] = t.GELU(hidden[i])
				} else {
					activated[i] = t.ReLU(hidden[i])
				}
			}
			x[pos] = autograd.AddVectors(t, x[pos], autograd.Linear(t, activated, b.Proj))
		}
	}
	for pos := range x {
		x[pos] = autograd.LayerNorm(t, x[pos], m.FinalGamma, m.FinalBeta)
	}
	return x, nil
}

func (m *GPT) forward(t *autograd.Tape, ids []int, predict []bool) (autograd.Matrix, error) {
	c := m.Config
	t.Fused = c.Fused
	if len(ids) == 0 || len(ids) > c.Context {
		return nil, fmt.Errorf("input length must be in [1,%d]", c.Context)
	}
	x := make(autograd.Matrix, len(ids))
	for pos, id := range ids {
		if id < 0 || id >= c.VocabSize {
			return nil, fmt.Errorf("token ID %d outside vocabulary", id)
		}
		if c.ALiBi {
			x[pos] = m.Token[id]
		} else {
			x[pos] = autograd.AddVectors(t, m.Token[id], m.Position[pos])
		}
	}
	var slopes []float64
	if c.ALiBi {
		slopes = ALiBiSlopes(c.Heads)
	}
	for _, b := range m.Blocks {
		q, k, v := make(autograd.Matrix, len(ids)), make(autograd.Matrix, len(ids)), make(autograd.Matrix, len(ids))
		for pos := range x {
			normalized := autograd.LayerNorm(t, x[pos], b.Gamma1, b.Beta1)
			q[pos], k[pos], v[pos] = autograd.Linear(t, normalized, b.Q), autograd.Linear(t, normalized, b.K), autograd.Linear(t, normalized, b.V)
		}
		width := c.Dim / c.Heads
		var fusedContext autograd.Matrix
		if t.Fused {
			fusedContext = autograd.FusedCausalAttention(t, q, k, v, c.Heads, slopes)
		}
		for pos := range x {
			combined := make([]*autograd.Value, c.Dim)
			if t.Fused {
				combined = fusedContext[pos]
			} else {
				for h := 0; h < c.Heads; h++ {
					start, end := h*width, (h+1)*width
					// 因果掩码：只给 j<=pos 的位置计算分数，未来位置不会进入图。
					scores := make([]*autograd.Value, pos+1)
					for j := range scores {
						scores[j] = t.Scale(t.Dot(q[pos][start:end], k[j][start:end]), 1/math.Sqrt(float64(width)))
						if slopes != nil {
							scores[j] = t.Add(scores[j], &autograd.Value{Data: -slopes[h] * float64(pos-j)})
						}
					}
					attention := t.Softmax(scores)
					for channel := start; channel < end; channel++ {
						sum := &autograd.Value{}
						for j, weight := range attention {
							sum = t.Add(sum, t.Mul(weight, v[j][channel]))
						}
						combined[channel] = sum
					}
				}
			}
			// 第一次残差：X + Attention(LN(X))。
			x[pos] = autograd.AddVectors(t, x[pos], autograd.Linear(t, combined, b.Out))
			// 第二次残差：U + FFN(LN(U))，FFN 宽度 4D。
			hidden := autograd.Linear(t, autograd.LayerNorm(t, x[pos], b.Gamma2, b.Beta2), b.FC)
			// 保留线性层的输出引用，供融合反传使用；激活结果写入新切片。
			activated := make([]*autograd.Value, len(hidden))
			for i := range hidden {
				if c.GELU {
					activated[i] = t.GELU(hidden[i])
				} else {
					activated[i] = t.ReLU(hidden[i])
				}
			}
			x[pos] = autograd.AddVectors(t, x[pos], autograd.Linear(t, activated, b.Proj))
		}
	}
	logits := make(autograd.Matrix, len(ids))
	for pos := range x {
		if predict != nil && !predict[pos] {
			continue
		}
		logits[pos] = autograd.Linear(t, autograd.LayerNorm(t, x[pos], m.FinalGamma, m.FinalBeta), m.Head)
	}
	return logits, nil
}

func MaskedLoss(t *autograd.Tape, logits autograd.Matrix, targets []int, mask []bool) (*autograd.Value, error) {
	return WeightedMaskedLoss(t, logits, targets, mask, nil)
}

func WeightedMaskedLoss(t *autograd.Tape, logits autograd.Matrix, targets []int, mask []bool, weights []float64) (*autograd.Value, error) {
	return WeightedMaskedLossNormalized(t, logits, targets, mask, weights, 0)
}

// weightedMaskedLossNormalized optionally retains a pre-mask denominator.
// normalizer=0 preserves the legacy sum-of-active-weights behavior.
func WeightedMaskedLossNormalized(t *autograd.Tape, logits autograd.Matrix, targets []int, mask []bool, weights []float64, normalizer float64) (*autograd.Value, error) {
	if len(logits) != len(targets) || len(mask) != len(targets) {
		return nil, fmt.Errorf("supervision length mismatch")
	}
	if weights != nil && len(weights) != len(targets) {
		return nil, fmt.Errorf("loss weight length mismatch")
	}
	loss, count := &autograd.Value{}, 0.0
	for pos, id := range targets {
		if mask[pos] {
			weight := 1.0
			if weights != nil {
				weight = weights[pos]
			}
			if !autograd.Finite(weight) || weight <= 0 {
				return nil, fmt.Errorf("supervised weight must be finite and positive")
			}
			if id < 0 || id >= len(logits[pos]) {
				return nil, fmt.Errorf("invalid supervised target")
			}
			term := t.CrossEntropy(logits[pos], id)
			if weight != 1 {
				term = t.Scale(term, weight)
			}
			loss = t.Add(loss, term)
			count += weight
		}
	}
	if normalizer == 0 {
		normalizer = count
	}
	if count == 0 || !autograd.Finite(normalizer) || normalizer <= 0 {
		return nil, fmt.Errorf("no supervised answer tokens")
	}
	return t.Scale(loss, 1/normalizer), nil
}

func (m *GPT) TrainStepMasked(input, targets []int, mask []bool, optimizer *optim.Adam) (float64, error) {
	return m.TrainStepWeighted(input, targets, mask, nil, optimizer)
}

func (m *GPT) TrainStepWeighted(input, targets []int, mask []bool, weights []float64, optimizer *optim.Adam) (float64, error) {
	loss, err := m.BackwardWeighted(input, targets, mask, weights, true)
	if err != nil {
		return 0, err
	}
	return loss, optimizer.Step()
}

func (m *GPT) BackwardWeighted(input, targets []int, mask []bool, weights []float64, clear bool) (float64, error) {
	return m.BackwardWeightedNormalized(input, targets, mask, weights, 0, clear)
}

func (m *GPT) BackwardWeightedNormalized(input, targets []int, mask []bool, weights []float64, normalizer float64, clear bool) (float64, error) {
	if len(input) != len(targets) {
		return 0, fmt.Errorf("input and targets must have equal length")
	}
	if clear {
		m.ZeroGrad()
	}
	tape := &autograd.Tape{}
	logits, err := m.ForwardMasked(tape, input, mask)
	if err != nil {
		return 0, err
	}
	loss, err := WeightedMaskedLossNormalized(tape, logits, targets, mask, weights, normalizer)
	if err != nil {
		return 0, err
	}
	if !autograd.Finite(loss.Data) {
		return 0, fmt.Errorf("loss is not finite")
	}
	tape.Backward(loss)
	return loss.Data, nil
}

func SequenceLoss(t *autograd.Tape, logits autograd.Matrix, targets []int) *autograd.Value {
	loss := &autograd.Value{}
	for pos, target := range targets {
		loss = t.Add(loss, t.CrossEntropy(logits[pos], target))
	}
	return t.Scale(loss, 1/float64(len(targets)))
}

func (m *GPT) TrainStep(input, targets []int, optimizer *optim.Adam) (float64, error) {
	if len(input) != len(targets) {
		return 0, fmt.Errorf("input and targets must have equal length")
	}
	for _, id := range targets {
		if id < 0 || id >= m.Config.VocabSize {
			return 0, fmt.Errorf("target ID %d outside vocabulary", id)
		}
	}
	m.ZeroGrad()
	tape := &autograd.Tape{}
	logits, err := m.Forward(tape, input)
	if err != nil {
		return 0, err
	}
	loss := SequenceLoss(tape, logits, targets)
	if !autograd.Finite(loss.Data) {
		return 0, fmt.Errorf("loss is not finite")
	}
	tape.Backward(loss) // 一次反传，沿计算图回到所有被使用的参数。
	return loss.Data, optimizer.Step()
}
