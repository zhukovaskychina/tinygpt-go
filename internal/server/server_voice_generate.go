package server

import (
	"context"
	"errors"
	"strings"
	"time"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/jsonstrict"

	"github.com/coder/websocket"
)

func validateVoiceJSON(b []byte) error { return jsonstrict.Validate(b) }

// Short sentences bound first audio latency and native cancellation latency.
// This changes segmentation only; no text rewriting or semantic routing.
type voiceSentences struct{ pending []rune }

type voicePacer struct{ next time.Time }

func (p *voicePacer) delay(now time.Time, samples, rate int) time.Duration {
	if p.next.Before(now) {
		p.next = now
	}
	due := p.next.Add(-400 * time.Millisecond)
	p.next = p.next.Add(time.Duration(samples) * time.Second / time.Duration(rate))
	if due.After(now) {
		return due.Sub(now)
	}
	return 0
}

func (s *voiceSentences) push(text string, final bool) []string {
	s.pending = append(s.pending, []rune(text)...)
	var out []string
	for len(s.pending) > 0 {
		cut := 0
		for i, r := range s.pending {
			if strings.ContainsRune("。！？!?；;", r) && i >= 7 {
				cut = i + 1
				break
			}
			if i == 39 {
				cut = 40
				break
			}
		}
		if cut == 0 {
			if !final {
				break
			}
			cut = len(s.pending)
		}
		p := string(s.pending[:cut])
		s.pending = s.pending[cut:]
		if strings.TrimSpace(p) != "" {
			out = append(out, p)
		}
	}
	return out
}

func (v *voiceSession) generate(ctx context.Context, id uint32, question string, history []data.Message) voiceTurnResult {
	r := voiceTurnResult{id: id, question: question}
	m := v.server.models[v.config.model]
	messages := append(history, data.Message{Role: "user", Content: question})
	prefix, err := data.BuildChatPrefix(m.tokenizer, m.persona, messages)
	if err != nil {
		r.err = errors.New("模型无法编码识别出的文字。")
		return r
	}
	if len(prefix) > m.model.Config.Context-128 {
		r.err = errors.New("对话已超过模型上下文，请新建会话。")
		return r
	}
	select {
	case v.server.slots <- struct{}{}:
	case <-ctx.Done():
		r.err = ctx.Err()
		return r
	default:
		r.err = errors.New("模型正在忙，请稍后再说。")
		return r
	}
	workCtx, cancel := context.WithCancel(ctx)
	defer cancel()
	sentences := make(chan string, 16)
	synthDone := make(chan error, 1)
	go func() {
		var seq uint32
		pacer := voicePacer{}
		var audioRate int
		for sentence := range sentences {
			err := v.server.voice.backend.Synthesize(workCtx, sentence, func(pcm []byte, rate int) error {
				if err := workCtx.Err(); err != nil {
					return err
				}
				if rate < 8000 || rate > 96000 || len(pcm)%2 != 0 {
					return errors.New("invalid synthesized PCM format")
				}
				if audioRate != 0 && audioRate != rate {
					return errors.New("synthesized sample rate changed within a turn")
				}
				audioRate = rate
				// At most 400ms of lead on the wire; don't build a whole-answer audio backlog.
				for len(pcm) > 0 {
					n := len(pcm)
					if n > 4800 {
						n = 4800
					}
					if delay := pacer.delay(time.Now(), n/2, rate); delay > 0 {
						timer := time.NewTimer(delay)
						select {
						case <-workCtx.Done():
							timer.Stop()
							return workCtx.Err()
						case <-timer.C:
						}
					}
					frame := voiceAudioFrame(id, seq, rate, pcm[:n])
					if err := v.packet(voicePacket{kind: websocket.MessageBinary, data: frame, turn: id}); err != nil {
						return err
					}
					seq++
					pcm = pcm[n:]
				}
				return nil
			})
			if err != nil {
				cancel()
				synthDone <- err
				return
			}
		}
		synthDone <- nil
	}()
	segmenter := voiceSentences{}
	var text strings.Builder
	emit := func(delta string) error {
		if err := workCtx.Err(); err != nil {
			return err
		}
		text.WriteString(delta)
		if err := v.event(voiceEvent{Type: "answer_delta", TurnID: id, Text: delta}); err != nil {
			return err
		}
		for _, sentence := range segmenter.push(delta, false) {
			select {
			case sentences <- sentence:
			case <-workCtx.Done():
				return workCtx.Err()
			}
		}
		return nil
	}
	run := v.server.generate
	if run == nil {
		run = generate.GenerateStream
	}
	generationStarted := time.Now()
	var lastMetric time.Time
	options := generate.GenerationOptions{MaxTokens: 128, Temperature: 0, Seed: 42, StopTokenID: m.stopToken}
	options.OnProgress = func(sampled int) error {
		now := time.Now()
		if !lastMetric.IsZero() && now.Sub(lastMetric) < 100*time.Millisecond {
			return nil
		}
		lastMetric = now
		metrics := generationMetrics(sampled, now.Sub(generationStarted), false)
		return v.event(voiceEvent{Type: "generation_metrics", TurnID: id, Metrics: &metrics})
	}
	result, genErr := run(workCtx, m.model, m.tokenizer, prefix, options, emit)
	generationElapsed := time.Since(generationStarted)
	<-v.server.slots
	if genErr == nil && strings.TrimSpace(text.String()) == "" {
		genErr = errors.New("模型未生成可朗读的回答，请换一种问法。")
		cancel()
	}
	if genErr == nil && result.FinishReason != "stop" && result.FinishReason != "length" {
		genErr = errors.New("invalid generation finish reason")
	}
	if genErr == nil {
		metrics := generationMetrics(result.CompletionTokens, generationElapsed, true)
		if err := v.event(voiceEvent{Type: "generation_metrics", TurnID: id, Metrics: &metrics}); err != nil {
			genErr = err
			cancel()
		}
	}
	if genErr == nil {
		_ = v.event(voiceEvent{Type: "answer_done", TurnID: id, FinishReason: result.FinishReason})
		for _, sentence := range segmenter.push("", true) {
			select {
			case sentences <- sentence:
			case <-workCtx.Done():
				genErr = workCtx.Err()
			}
		}
	} else {
		cancel()
	}
	close(sentences)
	synthErr := <-synthDone
	if synthErr != nil {
		r.err = synthErr
	} else {
		r.err = genErr
	}
	if r.err == nil {
		r.err = ctx.Err()
	}
	r.answer = text.String()
	r.finish = result.FinishReason
	return r
}
