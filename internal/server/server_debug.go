package server

import (
	"context"
	"encoding/json"
	"fmt"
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

const debugMaxTokens = 256

type debugToken struct {
	ID    int    `json:"id"`
	Text  string `json:"text"`
	Label string `json:"label"`
	Stops bool   `json:"stops,omitempty"`
}

type debugCandidate struct {
	debugToken
	Logit       float64 `json:"logit"`
	Probability float64 `json:"probability"`
}

type debugTraceResponse struct {
	Model          string               `json:"model"`
	PrefixText     string               `json:"prefix_text"`
	Tokens         []debugToken         `json:"tokens"`
	Trace          *model.TokenTrace    `json:"trace"`
	Logits         []float64            `json:"logits"`
	Probabilities  []float64            `json:"probabilities"`
	Candidates     []debugCandidate     `json:"candidates"`
	NextToken      debugToken           `json:"next_token"`
	SamplingBudget int                  `json:"sampling_budget"`
	Sequence       []debugSequenceToken `json:"sequence"`
	Generation     []debugToken         `json:"generation"`
	GeneratedText  string               `json:"generated_text"`
	FinishReason   string               `json:"finish_reason"`
	OutputIndex    int                  `json:"output_index"`
}

// Only retain boundary vectors for other tokens. Full operator snapshots and
// attention rows are retained for the last query in Trace.
type debugSequenceToken struct {
	Embedding []float64   `json:"embedding"`
	Blocks    [][]float64 `json:"blocks"`
	FinalNorm []float64   `json:"final_norm"`
}

func debugTokenFor(tok *tokenizer.Tokenizer, id int) debugToken {
	t := debugToken{ID: id}
	switch {
	case id == tokenizer.BOS:
		t.Label = "BOS"
	case id == tokenizer.EOS:
		t.Label = "EOS"
	case id >= 2 && id < tok.ByteBase():
		t.Text = string(tok.Chars[id-2])
		t.Label = t.Text
		switch t.Text {
		case "\n":
			t.Label = "↵"
		case " ":
			t.Label = "␠"
		case "\t":
			t.Label = "⇥"
		case "\r":
			t.Label = "CR"
		}
	default:
		t.Label = fmt.Sprintf("byte 0x%02X", id-tok.ByteBase())
	}
	return t
}

func (s *chatServer) debugModel(c *gin.Context) {
	if !s.ready() {
		writeServerProblem(c, unavailableProblem())
		return
	}
	m, ok := s.models[c.Query("model")]
	if !ok {
		writeServerProblem(c, apiProblem(404, "model_not_found", "The requested model is not loaded.", "model"))
		return
	}
	config := m.model.Config
	position, activation := "learned", "ReLU"
	if config.ALiBi {
		position = "ALiBi"
	}
	if config.GELU {
		activation = "GELU"
	}
	c.Header("Cache-Control", "no-store")
	c.JSON(200, gin.H{"model": c.Query("model"), "config": config, "parameter_count": len(m.model.Parameters),
		"head_dim": config.Dim / config.Heads, "ffn_dim": 4 * config.Dim, "position_encoding": position,
		"activation": activation, "byte_fallback": m.tokenizer.ByteFallback, "max_trace_tokens": debugMaxTokens})
}

func (s *chatServer) debugTrace(c *gin.Context) {
	c.Header("Cache-Control", "no-store")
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
		Model    string            `json:"model"`
		Messages []json.RawMessage `json:"messages"`
		Step     int               `json:"step"`
	}
	if problem := decodeServerObject(body, &raw, "", "model", "messages", "step"); problem != nil {
		writeServerProblem(c, problem)
		return
	}
	if raw.Step < 0 || raw.Step >= 128 {
		writeServerProblem(c, invalidRequest("Debug step must be in [0,127].", "step"))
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
	if len(prefix) > debugMaxTokens || len(prefix) >= m.model.Config.Context {
		writeServerProblem(c, apiProblem(400, "debug_context_length_exceeded", fmt.Sprintf("Debug supports at most %d input tokens including persona and history, with room for one output token. Shorten the input or omit history.", debugMaxTokens), "messages"))
		return
	}
	select {
	case s.slots <- struct{}{}:
		defer func() { <-s.slots }()
	default:
		writeServerProblem(c, apiProblem(429, "server_busy", "The model is busy. Retry after the active generation finishes.", ""))
		return
	}
	response := debugTraceResponse{Model: request.model, OutputIndex: raw.Step}
	response.SamplingBudget = min(128, m.model.Config.Context-len(prefix))
	var status generate.DecodeStatus
	output, err := generate.DecodeRun(ctx, m.model, slices.Clone(prefix), response.SamplingBudget, 1, 0, m.stopToken, true, &status, m.tokenizer, generate.Penalty{}, func(int) error { return nil })
	if err != nil {
		writeServerProblem(c, s.generationProblem(err))
		return
	}
	generated := output[len(prefix):]
	response.GeneratedText, err = m.tokenizer.DecodeStrict(generated)
	if err != nil {
		writeServerProblem(c, s.generationProblem(err))
		return
	}
	for _, id := range generated {
		response.Generation = append(response.Generation, debugTokenFor(m.tokenizer, id))
	}
	response.FinishReason = "length"
	if status.Reason == "stop" {
		stop := tokenizer.EOS
		if status.ProfileStopToken != 0 {
			stop = status.ProfileStopToken
		}
		token := debugTokenFor(m.tokenizer, stop)
		token.Stops = true
		response.Generation = append(response.Generation, token)
		response.FinishReason = "stop"
	}
	if raw.Step >= len(response.Generation) {
		writeServerProblem(c, apiProblem(400, "debug_step_out_of_range", "The requested output token does not exist; generation has already ended.", "step"))
		return
	}
	response.NextToken = response.Generation[raw.Step]
	prefix = append(slices.Clone(prefix), generated[:min(raw.Step, len(generated))]...)
	decoder := model.NewDecoder(m.model)
	response.Tokens = make([]debugToken, len(prefix))
	response.Sequence = make([]debugSequenceToken, len(prefix))
	for pos, id := range prefix {
		if err = ctx.Err(); err != nil {
			break
		}
		response.Tokens[pos] = debugTokenFor(m.tokenizer, id)
		var snapshot *model.TokenTrace
		var logits []float64
		logits, snapshot, err = decoder.TraceNext(id)
		if err != nil {
			break
		}
		point := debugSequenceToken{Embedding: snapshot.Embedding, FinalNorm: snapshot.FinalNorm, Blocks: make([][]float64, len(snapshot.Blocks))}
		for layer, block := range snapshot.Blocks {
			point.Blocks[layer] = block.Output
		}
		response.Sequence[pos] = point
		if pos == len(prefix)-1 {
			response.Logits, response.Trace = logits, snapshot
		}
	}
	if err != nil {
		writeServerProblem(c, s.generationProblem(err))
		return
	}
	response.PrefixText, err = m.tokenizer.DecodeStrict(prefix)
	if err != nil {
		response.PrefixText = "当前前缀含未完成的 UTF-8 字节。精确输入以 token ID 列表为准；下一个字节生成后才能解码成完整字符。"
	}
	maximum, total := math.Inf(-1), 0.0
	for _, logit := range response.Logits {
		if math.IsNaN(logit) || math.IsInf(logit, 0) {
			writeServerProblem(c, apiProblem(500, "invalid_logits", "The model returned non-finite logits.", ""))
			return
		}
		maximum = math.Max(maximum, logit)
	}
	response.Probabilities = make([]float64, len(response.Logits))
	order := make([]int, len(response.Logits))
	for id, logit := range response.Logits {
		response.Probabilities[id] = math.Exp(logit - maximum)
		total += response.Probabilities[id]
		order[id] = id
	}
	for id := range response.Probabilities {
		response.Probabilities[id] /= total
	}
	slices.SortStableFunc(order, func(a, b int) int {
		if response.Logits[a] > response.Logits[b] {
			return -1
		}
		if response.Logits[a] < response.Logits[b] {
			return 1
		}
		return 0
	})
	for _, id := range order[:min(10, len(order))] {
		response.Candidates = append(response.Candidates, debugCandidate{debugTokenFor(m.tokenizer, id), response.Logits[id], response.Probabilities[id]})
	}
	if err := ctx.Err(); err != nil {
		writeServerProblem(c, s.generationProblem(err))
		return
	}
	payload, err := json.Marshal(response)
	if err != nil {
		writeServerProblem(c, apiProblem(500, "response_encoding_failed", "Could not encode the debug trace.", ""))
		return
	}
	c.Header("Content-Type", "application/json; charset=utf-8")
	if err := newServerResponseWriter(c.Writer, s.writeTimeout).write(string(payload)); err != nil {
		s.logger.Warn("debug response write failed", "error_code", "response_write_failed")
		if !c.Writer.Written() && c.Request.Context().Err() == nil {
			writeServerProblem(c, apiProblem(500, "response_write_failed", "Could not write the debug trace.", ""))
		}
	}
}
