package main

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"unicode/utf8"
)

type GenerationOptions struct {
	MaxTokens   int
	Temperature float64 // zero means deterministic argmax
	Seed        int64
	Stop        []string
	StopTokenID int // -1 disables the profile boundary
}

type GenerationResult struct {
	FinishReason     string
	PromptTokens     int
	CompletionTokens int
}

var errTextStop = errors.New("generated stop string")

// GenerateStream emits during the shared decoding loop, with private KV/RNG
// state. The caller must keep model weights immutable for the request lifetime.
func GenerateStream(ctx context.Context, m *GPT, tok *Tokenizer, prefix []int, options GenerationOptions, emit func(string) error) (GenerationResult, error) {
	result := GenerationResult{PromptTokens: len(prefix)}
	if err := ctx.Err(); err != nil {
		return result, err
	}
	if tok.Size() != m.Config.VocabSize || len(prefix) == 0 {
		return result, fmt.Errorf("invalid model/tokenizer/prefix")
	}
	if options.MaxTokens < 1 || options.MaxTokens > m.Config.Context || len(prefix) > m.Config.Context-options.MaxTokens {
		return result, fmt.Errorf("prompt and completion exceed context")
	}
	if !finite(options.Temperature) || options.Temperature < 0 || options.Temperature > 2 {
		return result, fmt.Errorf("temperature must be in [0,2]")
	}
	if options.StopTokenID < -1 || options.StopTokenID >= tok.Size() || options.StopTokenID == BOS {
		return result, fmt.Errorf("invalid stop token")
	}
	if len(options.Stop) > 4 {
		return result, fmt.Errorf("at most four stop strings")
	}
	for _, stop := range options.Stop {
		if stop == "" || !utf8.ValidString(stop) {
			return result, fmt.Errorf("stop must be nonempty UTF-8")
		}
	}
	if _, err := tok.DecodeStrict(prefix); err != nil {
		return result, err
	}
	if emit == nil {
		return result, fmt.Errorf("emit callback required")
	}
	stream := newTextStream(tok, options.Stop, emit)
	temp := options.Temperature
	if temp == 0 {
		temp = 1
	}
	var status decodeStatus
	_, err := decodeRun(ctx, m, append([]int{}, prefix...), options.MaxTokens, temp, options.Seed, options.StopTokenID, options.Temperature == 0, &status, tok, func(id int) error {
		stopped, err := stream.push(id)
		if err != nil {
			return err
		}
		if stopped {
			return errTextStop
		}
		return ctx.Err()
	})
	result.CompletionTokens = status.Sampled
	if errors.Is(err, errTextStop) {
		result.FinishReason = "stop"
		return result, nil
	}
	if err != nil {
		return result, err
	}
	if err := ctx.Err(); err != nil {
		return result, err
	}
	if err := stream.finish(status.ProfileStopToken); err != nil {
		return result, err
	}
	if err := ctx.Err(); err != nil {
		return result, err
	}
	result.FinishReason = "length"
	if status.Reason == "stop" {
		result.FinishReason = "stop"
	}
	return result, nil
}

// BuildChatPrefix uses the trained CLI template and retains every supplied
// message. HTTP performs an explicit budget check instead of trimming history.
func BuildChatPrefix(tok *Tokenizer, p Persona, messages []Message) ([]int, error) {
	if len(messages) == 0 || len(messages)%2 != 1 {
		return nil, fmt.Errorf("messages must end with user after complete turns")
	}
	var b strings.Builder
	b.WriteString(p.Prefix())
	for i, message := range messages {
		role, label := "user", "问："
		if i%2 == 1 {
			role, label = "assistant", "答："
		}
		if message.Role != role || strings.TrimSpace(message.Content) == "" || !utf8.ValidString(message.Content) {
			return nil, fmt.Errorf("invalid message %d", i)
		}
		b.WriteString(label)
		b.WriteString(message.Content)
		b.WriteByte('\n')
	}
	b.WriteString("答：")
	ids, err := tok.EncodeUnknown(b.String())
	if err != nil {
		return nil, err
	}
	return append([]int{BOS}, ids...), nil
}
