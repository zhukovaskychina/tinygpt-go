// Package generate turns a model into sampled token sequences.
package generate

import (
	"context"
	"fmt"
	"math"
	"math/rand"
	"slices"

	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

// Generate 逐个生成 token；融合模型使用 KV Cache，滚动窗口时重建绝对位置。
func Generate(m *model.GPT, tok *tokenizer.Tokenizer, prompt string, count int, temperature float64, seed int64) (string, error) {
	return GenerateWithPenalty(m, tok, prompt, count, temperature, seed, Penalty{})
}

// GenerateWithPenalty is Generate with the evaluator's decoding guards.
func GenerateWithPenalty(m *model.GPT, tok *tokenizer.Tokenizer, prompt string, count int, temperature float64, seed int64, penalty Penalty) (string, error) {
	if tok.Size() != m.Config.VocabSize {
		return "", fmt.Errorf("tokenizer and model vocabulary sizes differ")
	}
	if count < 0 || !autograd.Finite(temperature) || temperature <= 0 {
		return "", fmt.Errorf("tokens>=0 and finite temperature>0 required")
	}
	prefix, err := tok.Encode(prompt)
	if err != nil {
		return "", err
	}
	ids := append([]int{tokenizer.BOS}, prefix...)
	ids, err = DecodeRun(context.Background(), m, ids, count, temperature, seed, -1, false, nil, tok, penalty, nil)
	if err != nil {
		return "", err
	}
	return tok.DecodeStrict(ids)
}

// GenerateIDs 对所有问题使用同一条生成路径，stop 只控制协议中的回合边界。
func GenerateIDs(m *model.GPT, ids []int, count int, temperature float64, seed int64, stop int) ([]int, error) {
	return DecodeIDs(m, ids, count, temperature, seed, stop, false)
}

func DecodeIDs(m *model.GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool) ([]int, error) {
	return DecodeIDsStatus(m, ids, count, temperature, seed, stop, greedy, nil)
}

type DecodeStatus struct {
	Reason           string
	Generated        int
	Sampled          int // includes the selected EOS or profile stop token
	ProfileStopToken int // sampled text boundary, or zero when none
}

func DecodeIDsStatus(m *model.GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *DecodeStatus) ([]int, error) {
	return DecodeWithTokenizer(m, ids, count, temperature, seed, stop, greedy, status, nil)
}

func DecodeWithTokenizer(m *model.GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *DecodeStatus, tok *tokenizer.Tokenizer) ([]int, error) {
	return DecodeRun(context.Background(), m, ids, count, temperature, seed, stop, greedy, status, tok, Penalty{}, nil)
}

// Penalty mirrors the evaluator's decoding guards: an OpenAI-style repetition
// penalty over the last Window generated tokens, and a no-repeat n-gram ban.
// Zero values disable both, so existing callers keep plain greedy decoding.
type Penalty struct {
	Repetition float64
	NoRepeatN  int
	Window     int
}

func (p Penalty) active() bool {
	return p.Repetition > 1 || p.NoRepeatN > 1
}

func (p Penalty) apply(logits []float64, produced []int) {
	if p.Repetition > 1 && len(produced) > 0 {
		start := 0
		if p.Window > 0 && len(produced) > p.Window {
			start = len(produced) - p.Window
		}
		seen := make(map[int]struct{}, len(produced)-start)
		for _, id := range produced[start:] {
			if _, ok := seen[id]; ok {
				continue
			}
			seen[id] = struct{}{}
			if id <= 0 || id >= len(logits) {
				continue
			}
			if logits[id] > 0 {
				logits[id] /= p.Repetition
			} else {
				logits[id] *= p.Repetition
			}
		}
	}
	n := p.NoRepeatN
	if n < 2 || len(produced) < n-1 {
		return
	}
	for j := 0; j+n <= len(produced); j++ {
		match := true
		for k := 0; k < n-1; k++ {
			if produced[j+k] != produced[len(produced)-(n-1)+k] {
				match = false
				break
			}
		}
		if match {
			if ban := produced[j+n-1]; ban > 0 && ban < len(logits) {
				logits[ban] = math.Inf(-1)
			}
		}
	}
}

// DecodeRun is shared by CLI and HTTP. onToken is synchronous: a failed write or
// cancellation stops computation before the next model step.
func DecodeRun(ctx context.Context, m *model.GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *DecodeStatus, tok *tokenizer.Tokenizer, penalty Penalty, onToken func(int) error) ([]int, error) {
	return decodeRun(ctx, m, ids, count, temperature, seed, stop, greedy, status, tok, penalty, nil, 0, nil, onToken)
}

func decodeRun(ctx context.Context, m *model.GPT, ids []int, count int, temperature float64, seed int64, stop int, greedy bool, status *DecodeStatus, tok *tokenizer.Tokenizer, penalty Penalty, startCache *model.Decoder, startLen int, onPrefill func(*model.Decoder), onToken func(int) error) ([]int, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if status != nil {
		*status = DecodeStatus{Reason: "limit"}
	}
	if count < 0 || !autograd.Finite(temperature) || temperature <= 0 {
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
		return tok != nil && tok.ByteFallback && stop >= 2 && stop < tok.ByteBase() && tok.Chars[stop-2] < 128 && id == tok.ByteBase()+int(tok.Chars[stop-2])
	}
	rng := rand.New(rand.NewSource(seed))
	cache := model.NewDecoder(m)
	processed := 0
	if startCache != nil && startLen > 0 && startLen <= len(ids) && startLen == len(startCache.Tokens()) && slices.Equal(startCache.Tokens(), ids[:startLen]) {
		cache = startCache.Clone()
		processed = startLen
	}
	produced := make([]int, 0, count)
	prefilled := false
	for step := 0; step < count; step++ {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		allowed := func(id int) bool { return filter == nil || filter.allowed(id, count-step) }
		window := ids
		if len(window) > m.Config.Context {
			window = window[len(window)-m.Config.Context:]
			// Learned absolute positions reset with the rolling window, so rebuild.
			cache = model.NewDecoder(m)
			processed = 0
		}
		var last []float64
		if m.Config.Fused || onToken != nil {
			for processed < len(window) {
				if err := ctx.Err(); err != nil {
					return nil, err
				}
				values, err := cache.Next(window[processed])
				if err != nil {
					return nil, err
				}
				last = values
				processed++
			}
			if onPrefill != nil && !prefilled {
				onPrefill(cache.Clone())
				prefilled = true
			}
		} else {
			mask := make([]bool, len(window))
			mask[len(mask)-1] = true
			logits, err := m.ForwardMasked(&autograd.Tape{}, window, mask)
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
				if !autograd.Finite(last[id]) {
					return nil, fmt.Errorf("non-finite decoding logit")
				}
			}
		}
		if penalty.active() && len(produced) > 0 {
			scaled := make([]float64, len(last))
			copy(scaled, last)
			penalty.apply(scaled, produced)
			last = scaled
		}
		if greedy {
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
			if next == tokenizer.EOS || matchesStop(next) {
				if status != nil {
					status.Reason = "stop"
					if next != tokenizer.EOS {
						status.ProfileStopToken = next
					}
				}
				break
			}
			ids = append(ids, next)
			produced = append(produced, next)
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
		if !autograd.Finite(total) || total <= 0 {
			return nil, fmt.Errorf("invalid sampling distribution")
		}
		threshold, next := rng.Float64()*total, tokenizer.EOS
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
		if next == tokenizer.EOS || matchesStop(next) {
			if status != nil {
				status.Reason = "stop"
				if next != tokenizer.EOS {
					status.ProfileStopToken = next
				}
			}
			break
		}
		ids = append(ids, next)
		produced = append(produced, next)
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
