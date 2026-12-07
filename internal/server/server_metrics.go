package server

import "time"

// Generation time includes prefill and synchronous output, excludes ASR/TTS playback.
type serverGenerationMetrics struct {
	CompletionTokens int     `json:"completion_tokens"`
	ElapsedMS        float64 `json:"elapsed_ms"`
	TokensPerSecond  float64 `json:"tokens_per_second"`
	Final            bool    `json:"final"`
}

func generationMetrics(tokens int, elapsed time.Duration, final bool) serverGenerationMetrics {
	if elapsed <= 0 {
		elapsed = time.Nanosecond
	}
	return serverGenerationMetrics{tokens, float64(elapsed) / float64(time.Millisecond), float64(tokens) / elapsed.Seconds(), final}
}

func (s *serverSSE) metrics(metrics serverGenerationMetrics) error {
	return s.json(struct {
		serverResponseMeta
		Choices []serverStreamChoice    `json:"choices"`
		Metrics serverGenerationMetrics `json:"metrics"`
	}{s.meta, []serverStreamChoice{}, metrics})
}
