package main

import (
	"context"
	"fmt"
	"math"
	"math/rand"
)

func finite(x float64) bool { return !math.IsNaN(x) && !math.IsInf(x, 0) }

// Adam 保存一阶、二阶梯度动量；Parameters 里的 Value 就是真正被修改的权重。
type Adam struct {
	params []*Value
	m, v   []float64
	step   int
	lr     float64
}

func NewAdam(params []*Value, lr float64) *Adam {
	return &Adam{params: params, m: make([]float64, len(params)), v: make([]float64, len(params)), lr: lr}
}

func (a *Adam) Step() error {
	if !finite(a.lr) || a.lr <= 0 {
		return fmt.Errorf("learning rate must be finite and positive")
	}
	norm := 0.0
	for _, p := range a.params {
		if !finite(p.Grad) {
			return fmt.Errorf("non-finite gradient")
		}
		if p.Grad != 0 {
			norm = math.Hypot(norm, p.Grad)
		}
	}
	clip := 1.0
	if norm > 1 {
		clip = 1 / norm
	}
	a.step++
	bias1, bias2 := 1-math.Pow(.9, float64(a.step)), 1-math.Pow(.999, float64(a.step))
	for i, p := range a.params {
		g := p.Grad * clip
		if g == 0 && a.m[i] == 0 && a.v[i] == 0 {
			continue
		}
		a.m[i] = .9*a.m[i] + .1*g
		a.v[i] = .999*a.v[i] + .001*g*g
		mhat := a.m[i] / bias1
		vhat := a.v[i] / bias2
		p.Data -= a.lr * mhat / (math.Sqrt(vhat) + 1e-8)
	}
	return nil
}

// Generate 逐个生成 token；融合模型使用 KV Cache，滚动窗口时重建绝对位置。
func Generate(m *GPT, tok *Tokenizer, prompt string, count int, temperature float64, seed int64) (string, error) {
	if tok.Size() != m.Config.VocabSize {
		return "", fmt.Errorf("tokenizer and model vocabulary sizes differ")
	}
	if count < 0 || !finite(temperature) || temperature <= 0 {
		return "", fmt.Errorf("tokens>=0 and finite temperature>0 required")
	}
	prefix, err := tok.Encode(prompt)
	if err != nil {
		return "", err
	}
	ids := append([]int{BOS}, prefix...)
	ids, err = decodeWithTokenizer(m, ids, count, temperature, seed, -1, false, nil, tok)
	if err != nil {
		return "", err
	}
	return tok.DecodeStrict(ids)
}

// generateIDs 对所有问题使用同一条生成路径，stop 只控制协议中的回合边界。
func generateIDs(m *GPT, ids []int, count int, temperature float64, seed int64, stop int) ([]int, error) {
	return decodeIDs(m, ids, count, temperature, seed, stop, false)
}

func decodeIDs(m *GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool) ([]int, error) {
	return decodeIDsStatus(m, ids, count, temperature, seed, stop, greedy, nil)
}

type decodeStatus struct {
	Reason           string
	Generated        int
	Sampled          int // includes the selected EOS or profile stop token
	ProfileStopToken int // sampled text boundary, or zero when none
}

func decodeIDsStatus(m *GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *decodeStatus) ([]int, error) {
	return decodeWithTokenizer(m, ids, count, temperature, seed, stop, greedy, status, nil)
}

func decodeWithTokenizer(m *GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *decodeStatus, tok *Tokenizer) ([]int, error) {
	return decodeRun(context.Background(), m, ids, count, temperature, seed, stop, greedy, status, tok, nil)
}

// decodeRun is shared by CLI and HTTP. onToken is synchronous: a failed write or
// cancellation stops computation before the next model step.
func decodeRun(ctx context.Context, m *GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *decodeStatus, tok *Tokenizer, onToken func(int) error) ([]int, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if status != nil {
		*status = decodeStatus{Reason: "limit"}
	}
	if count < 0 || !finite(temperature) || temperature <= 0 {
		return nil, fmt.Errorf("tokens>=0 and finite temperature>0 required")
	}
	if len(ids) == 0 {
		return nil, fmt.Errorf("empty decoding prefix")
	}
	var filter *utf8TokenFilter
	if tok != nil && tok.ByteFallback {
		if tok.Size() != m.Config.VocabSize {
			return nil, fmt.Errorf("tokenizer/model mismatch")
		}
		if _, err := tok.DecodeStrict(ids); err != nil {
			return nil, err
		}
		filter = &utf8TokenFilter{tok: tok}
	}
	matchesStop := func(id int) bool {
		if id == stop {
			return true
		}
		return tok != nil && tok.ByteFallback && stop >= 2 && stop < tok.byteBase() && tok.Chars[stop-2] < 128 && id == tok.byteBase()+int(tok.Chars[stop-2])
	}
	rng := rand.New(rand.NewSource(seed))
	cache := newDecoder(m)
	processed := 0
	for step := 0; step < count; step++ {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		allowed := func(id int) bool { return filter == nil || filter.allowed(id, count-step) }
		window := ids
		if len(window) > m.Config.Context {
			window = window[len(window)-m.Config.Context:]
			// Learned absolute positions reset with the rolling window, so rebuild.
			cache = newDecoder(m)
			processed = 0
		}
		var last []float64
		if m.Config.Fused || onToken != nil {
			for processed < len(window) {
				if err := ctx.Err(); err != nil {
					return nil, err
				}
				values, err := cache.next(window[processed])
				if err != nil {
					return nil, err
				}
				last = values
				processed++
			}
		} else {
			mask := make([]bool, len(window))
			mask[len(mask)-1] = true
			logits, err := m.ForwardMasked(&Tape{}, window, mask)
			if err != nil {
				return nil, err
			}
			last = make([]float64, len(logits[len(logits)-1]))
			for i, v := range logits[len(logits)-1] {
				last[i] = v.Data
			}
		}
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		if greedy {
			for id := 1; id < len(last); id++ {
				if !finite(last[id]) {
					return nil, fmt.Errorf("non-finite decoding logit")
				}
			}
			next := -1
			for id := 1; id < len(last); id++ {
				if allowed(id) && (next < 0 || last[id] > last[next]) {
					next = id
				}
			}
			if next < 0 {
				return nil, fmt.Errorf("no valid UTF-8 token")
			}
			if status != nil {
				status.Sampled++
			}
			if next == EOS || matchesStop(next) {
				if status != nil {
					status.Reason = "stop"
					if next != EOS {
						status.ProfileStopToken = next
					}
				}
				break
			}
			ids = append(ids, next)
			if filter != nil {
				filter.advance(next)
			}
			if status != nil {
				status.Generated++
			}
			if onToken != nil {
				if err := onToken(next); err != nil {
					return nil, err
				}
			}
			continue
		}
		// 稳定采样；BOS 只作为输入边界，不作为新字符生成。
		maxValue := math.Inf(-1)
		for id := 1; id < len(last); id++ {
			if allowed(id) {
				maxValue = math.Max(maxValue, last[id])
			}
		}
		prob, total := make([]float64, len(last)), 0.0
		for id := 1; id < len(last); id++ {
			if !allowed(id) {
				continue
			}
			prob[id] = math.Exp((last[id] - maxValue) / temperature)
			total += prob[id]
		}
		if !finite(total) || total <= 0 {
			return nil, fmt.Errorf("invalid sampling distribution")
		}
		threshold, next := rng.Float64()*total, EOS
		for id := 1; id < len(prob); id++ {
			threshold -= prob[id]
			if threshold < 0 {
				next = id
				break
			}
		}
		if status != nil {
			status.Sampled++
		}
		if next == EOS || matchesStop(next) {
			if status != nil {
				status.Reason = "stop"
				if next != EOS {
					status.ProfileStopToken = next
				}
			}
			break
		}
		ids = append(ids, next)
		if filter != nil {
			filter.advance(next)
		}
		if status != nil {
			status.Generated++
		}
		if onToken != nil {
			if err := onToken(next); err != nil {
				return nil, err
			}
		}
	}
	return ids, nil
}
