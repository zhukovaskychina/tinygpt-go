package server

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"slices"
	"strings"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/jsonstrict"
)

const (
	serverMaxBody         = 1 << 20
	serverMaxMessages     = 128
	serverMaxContext      = 4096
	serverModelMaxContext = 8192
)

type serverError struct {
	Message string  `json:"message"`
	Type    string  `json:"type"`
	Param   *string `json:"param"`
	Code    string  `json:"code"`
}

type serverErrorResponse struct {
	Error serverError `json:"error"`
}

type serverProblem struct {
	status int
	serverErrorResponse
}

func apiProblem(status int, code, message, param string) *serverProblem {
	kind := "invalid_request_error"
	switch status {
	case http.StatusUnauthorized:
		kind = "authentication_error"
	case http.StatusTooManyRequests:
		kind = "rate_limit_error"
	case http.StatusInternalServerError, http.StatusServiceUnavailable:
		kind = "server_error"
	}
	result := &serverProblem{status: status, serverErrorResponse: serverErrorResponse{Error: serverError{
		Message: message, Type: kind, Code: code,
	}}}
	if param != "" {
		result.Error.Param = &param
	}
	return result
}

func invalidRequest(message, param string) *serverProblem {
	return apiProblem(http.StatusBadRequest, "invalid_request", message, param)
}

type serverRequestData struct {
	Model               string            `json:"model"`
	Messages            []json.RawMessage `json:"messages"`
	Stream              bool              `json:"stream"`
	MaxTokens           *int              `json:"max_tokens"`
	MaxCompletionTokens *int              `json:"max_completion_tokens"`
	Temperature         *float64          `json:"temperature"`
	Seed                *int64            `json:"seed"`
	Stop                json.RawMessage   `json:"stop"`
	N                   *int              `json:"n"`
	StreamOptions       json.RawMessage   `json:"stream_options"`
}

type serverRequest struct {
	model          string
	messages       []data.Message
	stream         bool
	includeUsage   bool
	includeMetrics bool
	options        generate.GenerationOptions
}

// Decode exact field spellings, since encoding/json matches struct fields
// case-insensitively and silently ignores null for non-pointer scalars.
func decodeServerObject(data []byte, dst any, location string, fields ...string) *serverProblem {
	var object map[string]json.RawMessage
	if err := json.Unmarshal(data, &object); err != nil || object == nil {
		return invalidRequest("Expected a JSON object.", location)
	}
	for field, value := range object {
		param := field
		if location != "" {
			param = location + "." + field
		}
		if !slices.Contains(fields, field) {
			return apiProblem(http.StatusBadRequest, "unsupported_parameter", "This request parameter is not supported.", param)
		}
		if bytes.Equal(value, []byte("null")) {
			return invalidRequest("Null is not allowed for this parameter.", param)
		}
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(dst); err != nil {
		param := location
		if mismatch, ok := err.(*json.UnmarshalTypeError); ok && mismatch.Field != "" {
			param = mismatch.Field
			if location != "" {
				param = location + "." + param
			}
		}
		return invalidRequest("A request parameter has the wrong JSON type or is out of range.", param)
	}
	return nil
}

func parseServerRequest(payload []byte) (serverRequest, *serverProblem) {
	var request serverRequest
	if err := jsonstrict.Validate(payload); err != nil {
		return request, apiProblem(http.StatusBadRequest, "invalid_json", "Send one valid UTF-8 JSON value with unique keys and valid Unicode escapes.", "")
	}
	var raw serverRequestData
	if problem := decodeServerObject(payload, &raw, "", "model", "messages", "stream", "max_tokens", "max_completion_tokens", "temperature", "seed", "stop", "n", "stream_options"); problem != nil {
		return request, problem
	}
	if strings.TrimSpace(raw.Model) == "" {
		return request, invalidRequest("Model is required.", "model")
	}
	if len(raw.Messages) == 0 || len(raw.Messages) > serverMaxMessages {
		return request, invalidRequest(fmt.Sprintf("Messages must contain between 1 and %d entries.", serverMaxMessages), "messages")
	}
	request.model, request.stream = raw.Model, raw.Stream
	request.messages = make([]data.Message, len(raw.Messages))
	for i, rawMessage := range raw.Messages {
		location := fmt.Sprintf("messages[%d]", i)
		message := &request.messages[i]
		if problem := decodeServerObject(rawMessage, message, location, "role", "content"); problem != nil {
			return request, problem
		}
		if message.Role == "" {
			return request, invalidRequest("A message role is required.", location+".role")
		}
		if message.Role != "user" && message.Role != "assistant" {
			return request, apiProblem(http.StatusBadRequest, "unsupported_message_role", "Only user and assistant message roles are supported.", location+".role")
		}
		expected := "user"
		if i%2 != 0 {
			expected = "assistant"
		}
		if message.Role != expected {
			return request, invalidRequest("Messages must alternate between user and assistant, beginning with user.", location+".role")
		}
		if strings.TrimSpace(message.Content) == "" {
			return request, invalidRequest("Message content must be a nonempty text string.", location+".content")
		}
	}
	if len(request.messages)%2 == 0 {
		return request, invalidRequest("The final message must be from the user.", "messages")
	}
	if raw.N != nil && *raw.N != 1 {
		return request, invalidRequest("Only n=1 is supported.", "n")
	}
	if raw.MaxTokens != nil && raw.MaxCompletionTokens != nil {
		return request, invalidRequest("Supply max_completion_tokens or max_tokens, with a single token limit.", "max_completion_tokens")
	}
	options := generate.GenerationOptions{
		MaxTokens: 128, Temperature: 0.2, Seed: 42,
		RepetitionPenalty: 1.3, NoRepeatNGram: 4, PenaltyWindow: 64,
	}
	tokenField := "max_completion_tokens"
	if raw.MaxCompletionTokens != nil {
		options.MaxTokens = *raw.MaxCompletionTokens
	}
	if raw.MaxTokens != nil {
		options.MaxTokens = *raw.MaxTokens
		tokenField = "max_tokens"
	}
	if options.MaxTokens < 1 || options.MaxTokens > serverMaxContext {
		return request, invalidRequest(fmt.Sprintf("The token limit must be between 1 and %d.", serverMaxContext), tokenField)
	}
	if raw.Temperature != nil {
		options.Temperature = *raw.Temperature
	}
	if options.Temperature < 0 || options.Temperature > 2 {
		return request, invalidRequest("Temperature must be between 0 and 2.", "temperature")
	}
	if raw.Seed != nil {
		options.Seed = *raw.Seed
	}
	if len(raw.Stop) > 0 {
		var single string
		if err := json.Unmarshal(raw.Stop, &single); err == nil {
			options.Stop = []string{single}
		} else if err := json.Unmarshal(raw.Stop, &options.Stop); err != nil {
			return request, invalidRequest("Stop must be a string or an array of strings.", "stop")
		}
		if len(options.Stop) > 4 || slices.Contains(options.Stop, "") {
			return request, invalidRequest("Stop allows up to four nonempty strings.", "stop")
		}
	}
	if len(raw.StreamOptions) > 0 {
		if !request.stream {
			return request, invalidRequest("Stream options require stream=true.", "stream_options")
		}
		var streamOptions struct {
			IncludeUsage   bool `json:"include_usage"`
			IncludeMetrics bool `json:"include_metrics"`
		}
		if problem := decodeServerObject(raw.StreamOptions, &streamOptions, "stream_options", "include_usage", "include_metrics"); problem != nil {
			return request, problem
		}
		request.includeUsage = streamOptions.IncludeUsage
		request.includeMetrics = streamOptions.IncludeMetrics
	}
	request.options = options
	return request, nil
}

type serverResponseMeta struct {
	ID      string `json:"id"`
	Object  string `json:"object"`
	Created int64  `json:"created"`
	Model   string `json:"model"`
}

type serverUsage struct {
	PromptTokens     int `json:"prompt_tokens"`
	CompletionTokens int `json:"completion_tokens"`
	TotalTokens      int `json:"total_tokens"`
}

func usageFromGeneration(result generate.GenerationResult) serverUsage {
	return serverUsage{result.PromptTokens, result.CompletionTokens, result.PromptTokens + result.CompletionTokens}
}

type serverCompletion struct {
	serverResponseMeta
	Choices []serverCompletionChoice `json:"choices"`
	Usage   serverUsage              `json:"usage"`
}

type serverCompletionChoice struct {
	Index        int          `json:"index"`
	Message      data.Message `json:"message"`
	FinishReason string       `json:"finish_reason"`
}

type serverStreamEvent struct {
	serverResponseMeta
	Choices []serverStreamChoice `json:"choices"`
	Usage   *json.RawMessage     `json:"usage,omitempty"`
}

type serverStreamChoice struct {
	Index        int         `json:"index"`
	Delta        serverDelta `json:"delta"`
	FinishReason *string     `json:"finish_reason"`
}

type serverDelta struct {
	Role    string  `json:"role,omitempty"`
	Content *string `json:"content,omitempty"`
}
