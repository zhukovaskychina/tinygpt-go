package server

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"slices"

	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/jsonstrict"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"

	"github.com/gin-gonic/gin"
)

type debugTraceStreamEvent struct {
	Step          int               `json:"step"`
	Token         debugToken        `json:"token"`
	Trace         *model.TokenTrace `json:"trace"`
	Logits        []float64         `json:"logits"`
	Probabilities []float64         `json:"probabilities"`
	Candidates    []debugCandidate  `json:"candidates"`
}

type debugTraceStreamDone struct {
	Step         int    `json:"step"`
	FinishReason string `json:"finish_reason"`
	Done         bool   `json:"done"`
}

// debugDistribution 把 logits 转成 softmax 概率和 top10 候选。
func debugDistribution(tok *tokenizer.Tokenizer, logits []float64) ([]float64, []debugCandidate, error) {
	maximum, total := math.Inf(-1), 0.0
	for _, logit := range logits {
		if math.IsNaN(logit) || math.IsInf(logit, 0) {
			return nil, nil, errors.New("model returned non-finite logits")
		}
		maximum = math.Max(maximum, logit)
	}
	probabilities := make([]float64, len(logits))
	order := make([]int, len(logits))
	for id, logit := range logits {
		probabilities[id] = math.Exp(logit - maximum)
		total += probabilities[id]
		order[id] = id
	}
	for id := range probabilities {
		probabilities[id] /= total
	}
	slices.SortStableFunc(order, func(a, b int) int {
		if logits[a] > logits[b] {
			return -1
		}
		if logits[a] < logits[b] {
			return 1
		}
		return 0
	})
	candidates := make([]debugCandidate, 0, min(10, len(order)))
	for _, id := range order[:min(10, len(order))] {
		candidates = append(candidates, debugCandidate{debugTokenFor(tok, id), logits[id], probabilities[id]})
	}
	return probabilities, candidates, nil
}

// debugTraceStream 边生成边以 SSE 推送每个输出 token 的完整前向 trace。
func (s *chatServer) debugTraceStream(c *gin.Context) {
	c.Header("Content-Type", "text/event-stream; charset=utf-8")
	c.Header("Cache-Control", "no-store")
	c.Header("X-Accel-Buffering", "no")
	if !s.ready() {
		writeServerProblem(c, unavailableProblem())
		return
	}
	ctx, cancel := context.WithTimeout(c.Request.Context(), s.requestTimeout)
	defer cancel()
	unregister := context.AfterFunc(s.ctx, cancel)
	defer unregister()
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, serverMaxBody)
	body, err := io.ReadAll(c.Request.Body)
	if err != nil {
		writeServerProblem(c, invalidRequest("The debug request body must be at most 1 MiB.", ""))
		return
	}
	if err := jsonstrict.Validate(body); err != nil {
		writeServerProblem(c, invalidRequest("Send valid UTF-8 JSON with unique keys.", ""))
		return
	}
	var raw struct {
		Model     string            `json:"model"`
		Messages  []json.RawMessage `json:"messages"`
		MaxTokens int               `json:"max_tokens"`
	}
	if problem := decodeServerObject(body, &raw, "", "model", "messages", "max_tokens"); problem != nil {
		writeServerProblem(c, problem)
		return
	}
	if raw.MaxTokens == 0 {
		raw.MaxTokens = 128
	}
	if raw.MaxTokens < 0 || raw.MaxTokens > debugMaxTokens {
		writeServerProblem(c, invalidRequest("max_tokens must be in [0,256].", "max_tokens"))
		return
	}
	core, _ := json.Marshal(struct {
		Model    string            `json:"model"`
		Messages []json.RawMessage `json:"messages"`
	}{raw.Model, raw.Messages})
	request, problem := parseServerRequest(core)
	if problem != nil {
		writeServerProblem(c, problem)
		return
	}
	m, ok := s.models[request.model]
	if !ok {
		writeServerProblem(c, apiProblem(404, "model_not_found", "The requested model is not loaded.", "model"))
		return
	}
	prefix, err := data.BuildChatPrefix(m.tokenizer, m.persona, request.messages)
	if err != nil {
		writeServerProblem(c, invalidRequest("The model cannot encode these messages.", "messages"))
		return
	}
	if len(prefix) >= m.model.Config.Context || len(prefix)+raw.MaxTokens > m.model.Config.Context {
		writeServerProblem(c, apiProblem(400, "debug_context_length_exceeded", "Debug supports at most the model context including persona, history and requested output tokens.", "messages"))
		return
	}
	select {
	case s.slots <- struct{}{}:
		defer func() { <-s.slots }()
	default:
		writeServerProblem(c, apiProblem(429, "server_busy", "The model is busy. Retry after the active generation finishes.", ""))
		return
	}
	writer := newServerResponseWriter(c.Writer, s.writeTimeout)
	emit := func(step int, chosen int, logits []float64, trace *model.TokenTrace) error {
		probabilities, candidates, err := debugDistribution(m.tokenizer, logits)
		if err != nil {
			return err
		}
		event := debugTraceStreamEvent{
			Step:          step,
			Token:         debugTokenFor(m.tokenizer, chosen),
			Trace:         trace,
			Logits:        logits,
			Probabilities: probabilities,
			Candidates:    candidates,
		}
		payload, err := json.Marshal(event)
		if err != nil {
			return err
		}
		return writer.write("data: " + string(payload) + "\n\n")
	}
	steps, reason, err := generate.DecodeTraceStream(ctx, m.model, m.tokenizer, prefix, raw.MaxTokens, m.stopToken, emit)
	if err != nil {
		if !c.Writer.Written() && c.Request.Context().Err() == nil {
			writeServerProblem(c, s.generationProblem(err))
		}
		return
	}
	done, err := json.Marshal(debugTraceStreamDone{Step: steps, FinishReason: reason, Done: true})
	if err == nil {
		err = writer.write("data: " + string(done) + "\n\n")
	}
	if err == nil {
		err = writer.write("data: [DONE]\n\n")
	}
}
