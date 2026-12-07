package generate

import (
	"context"
	"fmt"

	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

// DecodeTraceStream 边生成边 trace：一次前向同时得到 logits 与完整内部快照，
// 逐 token 通过 onStep 同步回调（chosen 为刚选中的 token id，logits/trace 为
// 选中它之前的预测与快照）。采样与 DecodeRun 的贪心路径一致：UTF-8 过滤、
// 跳过 BOS、EOS/profile 停止。返回生成数与结束原因（"stop" 或 "limit"）。
func DecodeTraceStream(ctx context.Context, m *model.GPT, tok *tokenizer.Tokenizer, prefix []int, count int, stop int, onStep func(step int, chosen int, logits []float64, trace *model.TokenTrace) error) (int, string, error) {
	if err := ctx.Err(); err != nil {
		return 0, "", err
	}
	if count < 0 || len(prefix) == 0 {
		return 0, "", fmt.Errorf("tokens>=0 and non-empty decoding prefix required")
	}
	var filter *utf8TokenFilter
	if tok != nil && tok.ByteFallback {
		if tok.Size() != m.Config.VocabSize {
			return 0, "", fmt.Errorf("tokenizer/model mismatch")
		}
		if _, err := tok.DecodeStrict(prefix); err != nil {
			return 0, "", err
		}
		filter = &utf8TokenFilter{tok: tok}
	}
	matchesStop := func(id int) bool {
		if id == stop {
			return true
		}
		return tok != nil && tok.ByteFallback && stop >= 2 && stop < tok.ByteBase() && tok.Chars[stop-2] < 128 && id == tok.ByteBase()+int(tok.Chars[stop-2])
	}
	cache := model.NewDecoder(m)
	var logits []float64
	var trace *model.TokenTrace
	var err error
	for i, id := range prefix {
		if err := ctx.Err(); err != nil {
			return 0, "", err
		}
		if i < len(prefix)-1 {
			if _, err := cache.Next(id); err != nil {
				return 0, "", err
			}
			continue
		}
		logits, trace, err = cache.TraceNext(id)
		if err != nil {
			return 0, "", err
		}
	}
	step := 0
	for ; step < count; step++ {
		if err := ctx.Err(); err != nil {
			return step, "", err
		}
		allowed := func(id int) bool { return filter == nil || filter.allowed(id, count-step) }
		next := -1
		for id := 1; id < len(logits); id++ {
			if !autograd.Finite(logits[id]) {
				return step, "", fmt.Errorf("non-finite decoding logit")
			}
			if allowed(id) && (next < 0 || logits[id] > logits[next]) {
				next = id
			}
		}
		if next < 0 {
			return step, "", fmt.Errorf("no valid UTF-8 token")
		}
		if next == tokenizer.EOS || matchesStop(next) {
			return step, "stop", nil
		}
		if onStep != nil {
			if err := onStep(step, next, logits, trace); err != nil {
				return step, "", err
			}
		}
		if filter != nil {
			filter.advance(next)
		}
		logits, trace, err = cache.TraceNext(next)
		if err != nil {
			return step, "", err
		}
	}
	return step, "limit", nil
}
