package generate

import (
	"context"
	"errors"
	"fmt"
	"unicode/utf8"

	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

type GenerationOptions struct {
	MaxTokens   int
	Temperature float64 // zero means deterministic argmax
	Seed        int64
	Stop        []string
	StopTokenID int                     // -1 disables the profile boundary
	OnProgress  func(sampled int) error // actual sampled tokens, including buffered UTF-8/stop prefixes

	// RepetitionPenalty > 1 divides positive logits and multiplies negative
	// ones for tokens already generated in the last PenaltyWindow steps.
	// NoRepeatNGram > 1 forbids repeating an n-gram of that size. Both default
	// to off and mirror the six-ability evaluator's decoding guards.
	RepetitionPenalty float64
	NoRepeatNGram     int
	PenaltyWindow     int

	// PrefixCache is a decoder already advanced through PrefixLen shared tokens.
	PrefixCache *model.Decoder
	PrefixLen   int
	// OnPrefill receives a snapshot after the whole prompt has been consumed.
	OnPrefill func(*model.Decoder)
}

type GenerationResult struct {
	FinishReason     string
	PromptTokens     int
	CompletionTokens int
}

var errTextStop = errors.New("generated stop string")

// GenerateStream emits during the shared decoding loop, with private KV/RNG
// state. The caller must keep model weights immutable for the request lifetime.
func GenerateStream(ctx context.Context, m *model.GPT, tok *tokenizer.Tokenizer, prefix []int, options GenerationOptions, emit func(string) error) (GenerationResult, error) {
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
	if !autograd.Finite(options.Temperature) || options.Temperature < 0 || options.Temperature > 2 {
		return result, fmt.Errorf("temperature must be in [0,2]")
	}
	if options.StopTokenID < -1 || options.StopTokenID >= tok.Size() || options.StopTokenID == tokenizer.BOS {
		return result, fmt.Errorf("invalid stop token")
	}
	if len(options.Stop) > 4 {
		return result, fmt.Errorf("at most four stop strings")
	}
	if options.RepetitionPenalty != 0 && (options.RepetitionPenalty < 1 || options.RepetitionPenalty > 4) {
		return result, fmt.Errorf("repetition penalty must be in [1,4] or zero")
	}
	if options.NoRepeatNGram < 0 || options.NoRepeatNGram > 8 {
		return result, fmt.Errorf("no-repeat n-gram must be in [0,8]")
	}
	if options.PenaltyWindow < 0 || options.PenaltyWindow > 4096 {
		return result, fmt.Errorf("penalty window must be in [0,4096]")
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
	var status DecodeStatus
	penalty := Penalty{Repetition: options.RepetitionPenalty,
		NoRepeatN: options.NoRepeatNGram, Window: options.PenaltyWindow}
	_, err := decodeRun(ctx, m, append([]int{}, prefix...), options.MaxTokens, temp, options.Seed, options.StopTokenID, options.Temperature == 0, &status, tok, penalty, options.PrefixCache, options.PrefixLen, options.OnPrefill, func(id int) error {
		if options.OnProgress != nil {
			if err := options.OnProgress(status.Sampled); err != nil {
				return err
			}
		}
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
