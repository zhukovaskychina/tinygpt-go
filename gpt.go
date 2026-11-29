package main

import (
	"fmt"
	"math"
	"math/bits"
	"math/rand"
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

type block struct {
	q, k, v, out                 matrix
	fc, proj                     matrix
	gamma1, beta1, gamma2, beta2 []*Value
}

type GPT struct {
	Config                Config
	Parameters            []*Value
	token, position, head matrix
	blocks                []block
	finalGamma, finalBeta []*Value
}

// parameterCount 检查正维度及整数溢出；checkpoint 在分配内存之前复用此检查。
func (c Config) parameterCount() (int, error) {
	if c.VocabSize < 3 || c.Context < 1 || c.Context > 4096 || c.Dim < 2 || c.Heads < 1 || c.Layers < 1 || c.Dim%c.Heads != 0 {
		return 0, fmt.Errorf("invalid config: vocab>=3, context in [1,4096], dim>=2, heads>=1, layers>=1, and dim%%heads=0 required")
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
	if _, err := c.parameterCount(); err != nil {
		return nil, err
	}
	m := &GPT{Config: c}
	rng := rand.New(rand.NewSource(seed))
	// 所有参数都登记到 Parameters，供清零梯度、Adam 和 checkpoint 使用。
	alloc := func(rows, cols int, mean, std float64) matrix {
		w := make(matrix, rows)
		for i := range w {
			w[i] = make([]*Value, cols)
			for j := range w[i] {
				w[i][j] = &Value{Data: mean + std*rng.NormFloat64()}
				m.Parameters = append(m.Parameters, w[i][j])
			}
		}
		return w
	}
	d := c.Dim
	m.token, m.position = alloc(c.VocabSize, d, 0, .08), alloc(c.Context, d, 0, .08)
	for i := 0; i < c.Layers; i++ {
		m.blocks = append(m.blocks, block{
			q: alloc(d, d, 0, .08), k: alloc(d, d, 0, .08), v: alloc(d, d, 0, .08), out: alloc(d, d, 0, .08),
			fc: alloc(d, 4*d, 0, .08), proj: alloc(4*d, d, 0, .08),
			gamma1: alloc(1, d, 1, 0)[0], beta1: alloc(1, d, 0, 0)[0],
			gamma2: alloc(1, d, 1, 0)[0], beta2: alloc(1, d, 0, 0)[0],
		})
	}
	m.finalGamma, m.finalBeta = alloc(1, d, 1, 0)[0], alloc(1, d, 0, 0)[0]
	m.head = alloc(d, c.VocabSize, 0, .08)
	return m, nil
}

func (m *GPT) ZeroGrad() {
	for _, p := range m.Parameters {
		p.Grad = 0
	}
}

// Forward: [T] token IDs -> [T,V] logits。教学版一次处理一条序列，无 padding。
func (m *GPT) Forward(t *Tape, ids []int) (matrix, error) {
	return m.forward(t, ids, nil)
}

// ForwardMasked 仍计算全部上下文，只在监督位置计算词表投影，减少对话训练开销。
func (m *GPT) ForwardMasked(t *Tape, ids []int, mask []bool) (matrix, error) {
	if len(mask) != len(ids) {
		return nil, fmt.Errorf("prediction mask length mismatch")
	}
	return m.forward(t, ids, mask)
}

func (m *GPT) forward(t *Tape, ids []int, predict []bool) (matrix, error) {
	c := m.Config
	t.Fused = c.Fused
	if len(ids) == 0 || len(ids) > c.Context {
		return nil, fmt.Errorf("input length must be in [1,%d]", c.Context)
	}
	x := make(matrix, len(ids))
	for pos, id := range ids {
		if id < 0 || id >= c.VocabSize {
			return nil, fmt.Errorf("token ID %d outside vocabulary", id)
		}
		if c.ALiBi {
			x[pos] = m.token[id]
		} else {
			x[pos] = addVectors(t, m.token[id], m.position[pos])
		}
	}
	var slopes []float64
	if c.ALiBi {
		slopes = alibiSlopes(c.Heads)
	}
	for _, b := range m.blocks {
		q, k, v := make(matrix, len(ids)), make(matrix, len(ids)), make(matrix, len(ids))
		for pos := range x {
			normalized := layerNorm(t, x[pos], b.gamma1, b.beta1)
			q[pos], k[pos], v[pos] = linear(t, normalized, b.q), linear(t, normalized, b.k), linear(t, normalized, b.v)
		}
		width := c.Dim / c.Heads
		var fusedContext matrix
		if t.Fused {
			fusedContext = fusedCausalAttention(t, q, k, v, c.Heads, slopes)
		}
		for pos := range x {
			combined := make([]*Value, c.Dim)
			if t.Fused {
				combined = fusedContext[pos]
			} else {
				for h := 0; h < c.Heads; h++ {
					start, end := h*width, (h+1)*width
					// 因果掩码：只给 j<=pos 的位置计算分数，未来位置不会进入图。
					scores := make([]*Value, pos+1)
					for j := range scores {
						scores[j] = t.Scale(t.Dot(q[pos][start:end], k[j][start:end]), 1/math.Sqrt(float64(width)))
						if slopes != nil {
							scores[j] = t.Add(scores[j], &Value{Data: -slopes[h] * float64(pos-j)})
						}
					}
					attention := t.Softmax(scores)
					for channel := start; channel < end; channel++ {
						sum := &Value{}
						for j, weight := range attention {
							sum = t.Add(sum, t.Mul(weight, v[j][channel]))
						}
						combined[channel] = sum
					}
				}
			}
			// 第一次残差：X + Attention(LN(X))。
			x[pos] = addVectors(t, x[pos], linear(t, combined, b.out))
			// 第二次残差：U + FFN(LN(U))，FFN 宽度 4D。
			hidden := linear(t, layerNorm(t, x[pos], b.gamma2, b.beta2), b.fc)
			// 保留线性层的输出引用，供融合反传使用；激活结果写入新切片。
			activated := make([]*Value, len(hidden))
			for i := range hidden {
				if c.GELU {
					activated[i] = t.GELU(hidden[i])
				} else {
					activated[i] = t.ReLU(hidden[i])
				}
			}
			x[pos] = addVectors(t, x[pos], linear(t, activated, b.proj))
		}
	}
	logits := make(matrix, len(ids))
	for pos := range x {
		if predict != nil && !predict[pos] {
			continue
		}
		logits[pos] = linear(t, layerNorm(t, x[pos], m.finalGamma, m.finalBeta), m.head)
	}
	return logits, nil
}

func maskedLoss(t *Tape, logits matrix, targets []int, mask []bool) (*Value, error) {
	return weightedMaskedLoss(t, logits, targets, mask, nil)
}

func weightedMaskedLoss(t *Tape, logits matrix, targets []int, mask []bool, weights []float64) (*Value, error) {
	return weightedMaskedLossNormalized(t, logits, targets, mask, weights, 0)
}

// weightedMaskedLossNormalized optionally retains a pre-mask denominator.
// normalizer=0 preserves the legacy sum-of-active-weights behavior.
func weightedMaskedLossNormalized(t *Tape, logits matrix, targets []int, mask []bool, weights []float64, normalizer float64) (*Value, error) {
	if len(logits) != len(targets) || len(mask) != len(targets) {
		return nil, fmt.Errorf("supervision length mismatch")
	}
	if weights != nil && len(weights) != len(targets) {
		return nil, fmt.Errorf("loss weight length mismatch")
	}
	loss, count := &Value{}, 0.0
	for pos, id := range targets {
		if mask[pos] {
			weight := 1.0
			if weights != nil {
				weight = weights[pos]
			}
			if !finite(weight) || weight <= 0 {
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
	if count == 0 || !finite(normalizer) || normalizer <= 0 {
		return nil, fmt.Errorf("no supervised answer tokens")
	}
	return t.Scale(loss, 1/normalizer), nil
}

func (m *GPT) TrainStepMasked(input, targets []int, mask []bool, optimizer *Adam) (float64, error) {
	return m.TrainStepWeighted(input, targets, mask, nil, optimizer)
}

func (m *GPT) TrainStepWeighted(input, targets []int, mask []bool, weights []float64, optimizer *Adam) (float64, error) {
	loss, err := m.backwardWeighted(input, targets, mask, weights, true)
	if err != nil {
		return 0, err
	}
	return loss, optimizer.Step()
}

func (m *GPT) backwardWeighted(input, targets []int, mask []bool, weights []float64, clear bool) (float64, error) {
	return m.backwardWeightedNormalized(input, targets, mask, weights, 0, clear)
}

func (m *GPT) backwardWeightedNormalized(input, targets []int, mask []bool, weights []float64, normalizer float64, clear bool) (float64, error) {
	if len(input) != len(targets) {
		return 0, fmt.Errorf("input and targets must have equal length")
	}
	if clear {
		m.ZeroGrad()
	}
	tape := &Tape{}
	logits, err := m.ForwardMasked(tape, input, mask)
	if err != nil {
		return 0, err
	}
	loss, err := weightedMaskedLossNormalized(tape, logits, targets, mask, weights, normalizer)
	if err != nil {
		return 0, err
	}
	if !finite(loss.Data) {
		return 0, fmt.Errorf("loss is not finite")
	}
	tape.Backward(loss)
	return loss.Data, nil
}

func sequenceLoss(t *Tape, logits matrix, targets []int) *Value {
	loss := &Value{}
	for pos, target := range targets {
		loss = t.Add(loss, t.CrossEntropy(logits[pos], target))
	}
	return t.Scale(loss, 1/float64(len(targets)))
}

func (m *GPT) TrainStep(input, targets []int, optimizer *Adam) (float64, error) {
	if len(input) != len(targets) {
		return 0, fmt.Errorf("input and targets must have equal length")
	}
	for _, id := range targets {
		if id < 0 || id >= m.Config.VocabSize {
			return 0, fmt.Errorf("target ID %d outside vocabulary", id)
		}
	}
	m.ZeroGrad()
	tape := &Tape{}
	logits, err := m.Forward(tape, input)
	if err != nil {
		return 0, err
	}
	loss := sequenceLoss(tape, logits, targets)
	if !finite(loss.Data) {
		return 0, fmt.Errorf("loss is not finite")
	}
	tape.Backward(loss) // 一次反传，沿计算图回到所有被使用的参数。
	return loss.Data, optimizer.Step()
}
