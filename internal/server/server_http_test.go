package server

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"unicode/utf8"

	"github.com/gin-gonic/gin"
)

const validChatBody = `{"model":"test-rabbit","messages":[{"role":"user","content":"你好"}]}`

func init() {
	gin.SetMode(gin.TestMode)
}

func newTestChatServer(t *testing.T, ctx context.Context, generate serverGenerate) *chatServer {
	t.Helper()
	persona := data.Persona{Name: "兔", City: "沪", Grade: "三", Father: "兔爸"}
	tok := tokenizer.NewTokenizer(persona.Prefix() + "问：答：你好朋友�")
	model, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 1, Layers: 1}, 1)
	if err != nil {
		t.Fatal(err)
	}
	line, _ := tok.SingleRuneID('\n')
	return &chatServer{
		ctx: ctx, generate: generate, logger: slog.New(slog.NewTextHandler(io.Discard, nil)),
		models: map[string]serverModel{"test-rabbit": {model: model, tokenizer: tok, persona: persona, stopToken: line}},
		slots:  make(chan struct{}, 1), requestTimeout: 3 * time.Second, writeTimeout: time.Second,
	}
}

func recordChat(s *chatServer, body string) *httptest.ResponseRecorder {
	rec := httptest.NewRecorder()
	req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	s.router().ServeHTTP(rec, req)
	return rec
}

func addChatFields(fields string) string {
	return strings.TrimSuffix(validChatBody, "}") + "," + fields + "}"
}

func requireServerError(t *testing.T, rec *httptest.ResponseRecorder, status int, code string) {
	t.Helper()
	var response serverErrorResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &response); err != nil {
		t.Fatalf("error response %q: %v", rec.Body.String(), err)
	}
	if rec.Code != status || response.Error.Code != code || response.Error.Message == "" {
		t.Fatalf("HTTP %d, got %s; want HTTP %d with code %q", rec.Code, rec.Body, status, code)
	}
}

func TestServerStrictRequests(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	for _, test := range []struct {
		name, body, code string
		status           int
	}{
		{"unknown model", strings.Replace(validChatBody, "test-rabbit", "out/private.json", 1), "model_not_found", 404},
		{"missing model", `{"messages":[{"role":"user","content":"你好"}]}`, "invalid_request", 400},
		{"trailing value", validChatBody + "{}", "invalid_json", 400},
		{"duplicate field", addChatFields(`"model":"test-rabbit"`), "invalid_json", 400},
		{"escaped duplicate", addChatFields(`"mo\u0064el":"test-rabbit"`), "invalid_json", 400},
		{"unpaired surrogate", strings.Replace(validChatBody, "你好", `\ud800`, 1), "invalid_json", 400},
		{"invalid utf8", strings.Replace(validChatBody, "你好", "\xff", 1), "invalid_json", 400},
		{"null body", "null", "invalid_request", 400},
		{"array body", "[]", "invalid_request", 400},
		{"unknown tool field", addChatFields(`"tools":[]`), "unsupported_parameter", 400},
		{"case alias", addChatFields(`"Stream":true`), "unsupported_parameter", 400},
		{"nullable stream", addChatFields(`"stream":null`), "invalid_request", 400},
		{"wrong type", addChatFields(`"stream":"true"`), "invalid_request", 400},
		{"both token options", addChatFields(`"max_tokens":1,"max_completion_tokens":1`), "invalid_request", 400},
		{"negative token budget", addChatFields(`"max_tokens":-1`), "invalid_request", 400},
		{"minimum token budget", addChatFields(`"max_tokens":0`), "invalid_request", 400},
		{"oversize token budget", addChatFields(`"max_tokens":4097`), "invalid_request", 400},
		{"fractional seed", addChatFields(`"seed":1.5`), "invalid_request", 400},
		{"overflowing seed", addChatFields(`"seed":9223372036854775808`), "invalid_request", 400},
		{"temperature range", addChatFields(`"temperature":2.01`), "invalid_request", 400},
		{"negative temperature", addChatFields(`"temperature":-0.01`), "invalid_request", 400},
		{"multiple choices", addChatFields(`"n":2`), "invalid_request", 400},
		{"empty stop", addChatFields(`"stop":""`), "invalid_request", 400},
		{"null array item", addChatFields(`"stop":["x",null]`), "invalid_request", 400},
		{"too many stops", addChatFields(`"stop":["a","b","c","d","e"]`), "invalid_request", 400},
		{"stream options with no stream", addChatFields(`"stream_options":{"include_usage":false}`), "invalid_request", 400},
		{"unknown stream option", addChatFields(`"stream":true,"stream_options":{"include_usage":true,"foo":1}`), "unsupported_parameter", 400},
		{"null usage", addChatFields(`"stream":true,"stream_options":{"include_usage":null}`), "invalid_request", 400},
		{"system role", strings.Replace(validChatBody, "user", "system", 1), "unsupported_message_role", 400},
		{"tool role", strings.Replace(validChatBody, "user", "tool", 1), "unsupported_message_role", 400},
		{"assistant first", strings.Replace(validChatBody, "user", "assistant", 1), "invalid_request", 400},
		{"assistant last", strings.Replace(validChatBody, "}]}", `},{"role":"assistant","content":"回复"}]}`, 1), "invalid_request", 400},
		{"consecutive users", strings.Replace(validChatBody, "}]}", `},{"role":"user","content":"继续"},{"role":"user","content":"继续"}]}`, 1), "invalid_request", 400},
		{"message field", strings.Replace(validChatBody, `"role"`, `"name":"x","role"`, 1), "unsupported_parameter", 400},
		{"array content", strings.Replace(validChatBody, `"你好"`, `[{"type":"text","text":"你好"}]`, 1), "invalid_request", 400},
		{"null content", strings.Replace(validChatBody, `"你好"`, "null", 1), "invalid_request", 400},
		{"message count", `{"model":"test-rabbit","messages":[` + strings.Repeat(`{"role":"user","content":"你好"},`, serverMaxMessages) + `{"role":"user","content":"你好"}]}`, "invalid_request", 400},
		{"body too large", strings.Repeat(" ", (1<<20)+1), "request_too_large", 400},
	} {
		t.Run(test.name, func(t *testing.T) {
			requireServerError(t, recordChat(s, test.body), test.status, test.code)
		})
	}
}

func postServerRequest(t *testing.T, srv *httptest.Server, body string) (*http.Response, string) {
	t.Helper()
	client := *srv.Client()
	client.Timeout = 10 * time.Second
	response, err := client.Post(srv.URL+"/v1/chat/completions", "application/json", strings.NewReader(body))
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	data, err := io.ReadAll(response.Body)
	if err != nil {
		t.Fatal(err)
	}
	if !utf8.Valid(data) {
		t.Fatal("unexpected invalid UTF-8 response")
	}
	return response, string(data)
}

func sseData(t *testing.T, response string) []string {
	t.Helper()
	if !strings.HasSuffix(response, "\n\n") {
		t.Fatalf("expected a complete SSE data frame, got %q", response)
	}
	frames := strings.Split(strings.TrimSuffix(response, "\n\n"), "\n\n")
	for i, frame := range frames {
		if !strings.HasPrefix(frame, "data: ") {
			t.Fatalf("expected SSE data frame, got %q", frame)
		}
		frames[i] = strings.TrimPrefix(frame, "data: ")
	}
	return frames
}

func TestServerStreamErrorOmitsNormalFinish(t *testing.T) {
	s := newTestChatServer(t, t.Context(), func(_ context.Context, _ *model.GPT, _ *tokenizer.Tokenizer, prefix []int, _ generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		if err := emit("半句"); err != nil {
			return generate.GenerationResult{}, err
		}
		return generate.GenerationResult{PromptTokens: len(prefix), CompletionTokens: 1}, errors.New("private failure detail")
	})
	requireServerError(t, recordChat(s, validChatBody), 500, "generation_failed")
	srv := httptest.NewServer(s.router())
	defer srv.Close()
	response, text := postServerRequest(t, srv, addChatFields(`"stream":true`))
	frames := sseData(t, text)
	if response.StatusCode != 200 || len(frames) != 3 || !strings.Contains(frames[1], "半句") {
		t.Fatalf("HTTP %d stream %q", response.StatusCode, text)
	}
	var envelope serverErrorResponse
	if err := json.Unmarshal([]byte(frames[2]), &envelope); err != nil || envelope.Error.Code != "generation_failed" || strings.Contains(text, "private failure detail") {
		t.Fatalf("expected only the public stream error, got %q (%v)", text, err)
	}
	for _, frame := range frames[:2] {
		if !strings.Contains(frame, `"finish_reason":null`) || strings.Contains(frame, `"usage":`) {
			t.Fatalf("unexpected early finish/usage fields in %q", frame)
		}
	}
}

func TestServerRealCheckpointParityUsageAndStop(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	actual, err := LoadServerModel(data.DefaultChatCheckpoint, "data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	s.models = map[string]serverModel{"tinygpt-rabbit": actual}
	s.requestTimeout = 10 * time.Second
	srv := httptest.NewServer(s.router())
	defer srv.Close()

	body := `{"model":"tinygpt-rabbit","messages":[{"role":"user","content":"你是谁？"}],"temperature":0,"seed":123,"max_completion_tokens":64}`
	normal, data := postServerRequest(t, srv, body)
	var completion serverCompletion
	if err := json.Unmarshal([]byte(data), &completion); err != nil || normal.StatusCode != 200 || len(completion.Choices) != 1 {
		t.Fatalf("real completion HTTP %d: %s (%v)", normal.StatusCode, data, err)
	}
	want := completion.Choices[0]
	if want.Message.Role != "assistant" || len([]rune(want.Message.Content)) < 3 || want.FinishReason != "stop" ||
		completion.Object != "chat.completion" || completion.Model != "tinygpt-rabbit" || completion.Usage.CompletionTokens < 3 {
		t.Fatalf("unexpected model response %+v", completion)
	}
	streamed, wire := postServerRequest(t, srv, strings.TrimSuffix(body, "}")+`,"stream":true,"stream_options":{"include_usage":true}}`)
	frames := sseData(t, wire)
	if streamed.StatusCode != 200 || len(frames) < 5 || frames[len(frames)-1] != "[DONE]" {
		t.Fatalf("unexpected SSE (%d) %q", streamed.StatusCode, wire)
	}
	var text strings.Builder
	var meta serverResponseMeta
	for i, data := range frames[:len(frames)-1] {
		var chunk serverStreamEvent
		if err := json.Unmarshal([]byte(data), &chunk); err != nil {
			t.Fatalf("chunk %q: %v", data, err)
		}
		if i == 0 {
			meta = chunk.serverResponseMeta
			if meta.ID == completion.ID || meta.ID != streamed.Header.Get("X-Request-ID") || meta.Model != completion.Model ||
				meta.Object != "chat.completion.chunk" || meta.Created == 0 {
				t.Fatalf("unexpected stream metadata %+v", meta)
			}
		}
		if chunk.serverResponseMeta != meta {
			t.Fatalf("metadata changed at chunk %d", i)
		}
		if i == len(frames)-2 {
			var usage serverUsage
			if chunk.Choices == nil || len(chunk.Choices) != 0 || chunk.Usage == nil ||
				json.Unmarshal(*chunk.Usage, &usage) != nil || usage != completion.Usage ||
				usage.PromptTokens+usage.CompletionTokens != usage.TotalTokens {
				t.Fatalf("invalid or mismatched usage frame %q", data)
			}
			continue
		}
		if len(chunk.Choices) != 1 || !strings.Contains(data, `"usage":null`) {
			t.Fatalf("invalid choice frame %q", data)
		}
		choice := chunk.Choices[0]
		switch i {
		case 0:
			if choice.Delta.Role != "assistant" || choice.Delta.Content == nil || *choice.Delta.Content != "" || choice.FinishReason != nil {
				t.Fatalf("unexpected initial frame %q", data)
			}
		case len(frames) - 3:
			if choice.Delta != (serverDelta{}) || choice.FinishReason == nil || *choice.FinishReason != want.FinishReason {
				t.Fatalf("unexpected finish frame %q", data)
			}
		default:
			if choice.Delta.Role != "" || choice.Delta.Content == nil || choice.FinishReason != nil {
				t.Fatalf("unexpected text frame %q", data)
			}
			text.WriteString(*choice.Delta.Content)
		}
	}
	if text.String() != want.Message.Content {
		t.Fatalf("stream %q differs from JSON %q", text.String(), want.Message.Content)
	}

	// Stop at the first two real model characters, crossing token boundaries.
	stop, err := json.Marshal(string([]rune(text.String())[:2]))
	if err != nil {
		t.Fatal(err)
	}
	_, stopped := postServerRequest(t, srv, strings.TrimSuffix(body, "}")+`,"stream":true,"stop":`+string(stop)+"}")
	stopFrames := sseData(t, stopped)
	if len(stopFrames) != 3 || !strings.Contains(stopFrames[1], `"finish_reason":"stop"`) || stopFrames[2] != "[DONE]" {
		t.Fatalf("stop content leaked or wrong finish: %q", stopped)
	}
	t.Run("stop ending at hidden newline", func(t *testing.T) {
		const wantText = "我叫乌拉尔的野兔"
		wantUsage := serverUsage{PromptTokens: 48, CompletionTokens: 10, TotalTokens: 58}
		request := strings.TrimSuffix(body, "}") + `,"stop":"。\n"`
		normal, payload := postServerRequest(t, srv, request+"}")
		var result serverCompletion
		if err := json.Unmarshal([]byte(payload), &result); err != nil || normal.StatusCode != 200 || len(result.Choices) != 1 {
			t.Fatalf("HTTP %d: %q (%v)", normal.StatusCode, payload, err)
		}
		if choice := result.Choices[0]; choice.Message.Content != wantText || choice.FinishReason != "stop" || result.Usage != wantUsage {
			t.Errorf("JSON text=%q finish=%q usage=%+v", choice.Message.Content, choice.FinishReason, result.Usage)
		}

		streamed, payload := postServerRequest(t, srv, request+`,"stream":true,"stream_options":{"include_usage":true}}`)
		frames := sseData(t, payload)
		if streamed.StatusCode != 200 || len(frames) < 3 || frames[len(frames)-1] != "[DONE]" {
			t.Fatalf("unexpected SSE (%d) %q", streamed.StatusCode, payload)
		}
		var text strings.Builder
		var finish string
		var usage serverUsage
		for _, frame := range frames[:len(frames)-1] {
			var event serverStreamEvent
			if err := json.Unmarshal([]byte(frame), &event); err != nil {
				t.Fatal(err)
			}
			if len(event.Choices) == 0 {
				if event.Usage == nil || json.Unmarshal(*event.Usage, &usage) != nil {
					t.Fatalf("missing or invalid usage in %q", frame)
				}
				continue
			}
			choice := event.Choices[0]
			if choice.Delta.Content != nil {
				text.WriteString(*choice.Delta.Content)
			}
			if choice.FinishReason != nil {
				finish = *choice.FinishReason
			}
		}
		if text.String() != wantText || finish != "stop" || usage != wantUsage {
			t.Errorf("SSE text=%q finish=%q usage=%+v", text.String(), finish, usage)
		}
		t.Logf("JSON and SSE text=%q finish=%q usage=%+v", text.String(), finish, usage)
	})
	_, limited := postServerRequest(t, srv, strings.Replace(body, `"max_completion_tokens":64`, `"max_completion_tokens":1`, 1))
	var one serverCompletion
	if err := json.Unmarshal([]byte(limited), &one); err != nil || len(one.Choices) != 1 ||
		one.Choices[0].FinishReason != "length" || one.Usage.CompletionTokens != 1 {
		t.Fatalf("length limit response %q (%v)", limited, err)
	}
	t.Logf("real checkpoint returned %q with %+v, matched stream and stopped before the caller's stop sequence", text.String(), completion.Usage)
}

func TestServerConcurrentGenerationIsolation(t *testing.T) {
	var concurrent atomic.Bool
	started := make(chan struct{}, 2)
	release := make(chan struct{})
	s := newTestChatServer(t, t.Context(), func(ctx context.Context, model *model.GPT, tok *tokenizer.Tokenizer, prefix []int, options generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		if concurrent.Load() {
			started <- struct{}{}
			select {
			case <-release:
			case <-ctx.Done():
				return generate.GenerationResult{}, ctx.Err()
			}
		}
		return generate.GenerateStream(ctx, model, tok, prefix, options, emit)
	})
	actual, err := LoadServerModel(data.DefaultChatCheckpoint, "data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	s.models = map[string]serverModel{"tinygpt-rabbit": actual}
	s.requestTimeout = 10 * time.Second
	s.slots = make(chan struct{}, 2)
	srv := httptest.NewServer(s.router())
	defer srv.Close()
	defer func() {
		select {
		case <-release:
		default:
			close(release)
		}
	}()

	bodies := []string{
		`{"model":"tinygpt-rabbit","messages":[{"role":"user","content":"你是谁？"}],"temperature":0.7,"seed":17,"max_tokens":64}`,
		`{"model":"tinygpt-rabbit","messages":[{"role":"user","content":"你好 🙂\n第二行 A1"},{"role":"assistant","content":"你好！"},{"role":"user","content":"你爸爸叫什么？"}],"temperature":0.7,"seed":29,"max_tokens":64}`,
	}
	type observedCompletion struct {
		Choice serverCompletionChoice
		Usage  serverUsage
		err    error
	}
	client := *srv.Client()
	client.Timeout = 12 * time.Second
	complete := func(body string) observedCompletion {
		response, err := client.Post(srv.URL+"/v1/chat/completions", "application/json", strings.NewReader(body))
		if err != nil {
			return observedCompletion{err: err}
		}
		defer response.Body.Close()
		var completion serverCompletion
		if err := json.NewDecoder(response.Body).Decode(&completion); err != nil {
			return observedCompletion{err: err}
		}
		if response.StatusCode != 200 || len(completion.Choices) != 1 {
			return observedCompletion{err: fmt.Errorf("bad completion HTTP %d: %+v", response.StatusCode, completion)}
		}
		return observedCompletion{Choice: completion.Choices[0], Usage: completion.Usage}
	}
	baselines := make([]observedCompletion, len(bodies))
	for i, body := range bodies {
		baselines[i] = complete(body)
		if baselines[i].err != nil {
			t.Fatal(baselines[i].err)
		}
	}
	if baselines[0].Choice.Message.Content == baselines[1].Choice.Message.Content || baselines[0].Usage.PromptTokens == baselines[1].Usage.PromptTokens {
		t.Fatalf("test inputs must distinguish response and prompt lengths, got %+v", baselines)
	}
	concurrent.Store(true)
	answers := make([]chan observedCompletion, len(bodies))
	for i, body := range bodies {
		answers[i] = make(chan observedCompletion, 1)
		go func() { answers[i] <- complete(body) }()
	}
	for range bodies {
		select {
		case <-started:
		case <-time.After(2 * time.Second):
			t.Fatal("two real model requests did not enter generation together")
		}
	}
	close(release)
	for i, answer := range answers {
		got := <-answer
		if got.err != nil || got != baselines[i] {
			t.Fatalf("request %d changed during concurrent generation: sequential=%+v concurrent=%+v", i, baselines[i], got)
		}
	}
}

func TestServerShutdownAndRequestDeadlineInterruptGeneration(t *testing.T) {
	for _, test := range []struct {
		name     string
		timeout  time.Duration
		shutdown bool
		wantCode string
	}{
		{"shutdown", 3 * time.Second, true, "server_unavailable"},
		{"deadline", 100 * time.Millisecond, false, "generation_timeout"},
	} {
		t.Run(test.name, func(t *testing.T) {
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			entered := make(chan struct{})
			s := newTestChatServer(t, ctx, func(ctx context.Context, _ *model.GPT, _ *tokenizer.Tokenizer, prefix []int, _ generate.GenerationOptions, _ func(string) error) (generate.GenerationResult, error) {
				close(entered)
				<-ctx.Done()
				return generate.GenerationResult{PromptTokens: len(prefix)}, ctx.Err()
			})
			s.requestTimeout = test.timeout
			srv := httptest.NewServer(s.router())
			defer srv.Close()
			if test.shutdown {
				go func() {
					select {
					case <-entered:
						cancel()
					case <-ctx.Done():
					}
				}()
			}
			resp, wire := postServerRequest(t, srv, addChatFields(`"stream":true`))
			frames := sseData(t, wire)
			if resp.StatusCode != 200 || len(frames) != 2 || !strings.Contains(frames[1], `"code":"`+test.wantCode+`"`) {
				t.Fatalf("expected the interrupted stream's error, got HTTP %d %q", resp.StatusCode, wire)
			}
		})
	}
}

func TestServerWriteDeadlineReleasesUnreadStream(t *testing.T) {
	writeResult := make(chan error, 1)
	s := newTestChatServer(t, t.Context(), func(_ context.Context, _ *model.GPT, _ *tokenizer.Tokenizer, _ []int, _ generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		err := emit(strings.Repeat("x", 4<<20))
		writeResult <- err
		return generate.GenerationResult{}, err
	})
	s.writeTimeout = 150 * time.Millisecond
	srv := httptest.NewServer(s.router())
	defer srv.Close()
	conn, err := net.Dial("tcp", srv.Listener.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	if err := conn.(*net.TCPConn).SetReadBuffer(1024); err != nil {
		t.Fatal(err)
	}
	body := addChatFields(`"stream":true`)
	if _, err := fmt.Fprintf(conn, "POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s", len(body), body); err != nil {
		t.Fatal(err)
	}
	select {
	case err := <-writeResult:
		var timeout net.Error
		if !errors.As(err, &timeout) || !timeout.Timeout() {
			t.Fatalf("the stream write did not reach its deadline: %v", err)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("an unread response blocked beyond its write deadline")
	}
	deadline := time.After(2 * time.Second)
	for len(s.slots) != 0 {
		select {
		case <-deadline:
			t.Fatal("failed write retained generation slot")
		case <-time.After(time.Millisecond):
		}
	}
}

func TestServerWriteDeadlineReleasesUnreadCompletion(t *testing.T) {
	generated := make(chan struct{})
	finished := make(chan struct{})
	s := newTestChatServer(t, t.Context(), func(_ context.Context, _ *model.GPT, _ *tokenizer.Tokenizer, prefix []int, options generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		text := " 兔\n\"好\" "
		if options.MaxTokens == 1 {
			text = strings.Repeat("x", 4<<20)
		}
		err := emit(text)
		if options.MaxTokens == 1 {
			close(generated)
		}
		return generate.GenerationResult{FinishReason: "stop", PromptTokens: len(prefix), CompletionTokens: 1}, err
	})
	s.writeTimeout = 150 * time.Millisecond
	var logs bytes.Buffer
	s.logger = slog.New(slog.NewTextHandler(&logs, nil))
	router := s.router()
	srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-Test-Case") == "unread" {
			router.ServeHTTP(testChunkedResponseWriter{w}, r)
			close(finished)
			return
		}
		router.ServeHTTP(w, r)
	}))
	srv.Config.ConnContext = func(ctx context.Context, conn net.Conn) context.Context {
		if err := conn.(*net.TCPConn).SetWriteBuffer(1024); err != nil {
			t.Errorf("constrain TCP send buffer: %v", err)
		}
		return ctx
	}
	srv.Start()
	defer srv.Close()
	conn, err := net.Dial("tcp", srv.Listener.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	if err := conn.(*net.TCPConn).SetReadBuffer(1024); err != nil {
		t.Fatal(err)
	}
	body := addChatFields(`"max_tokens":1`)
	if _, err := fmt.Fprintf(conn, "POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-Test-Case: unread\r\nContent-Length: %d\r\n\r\n%s", len(body), body); err != nil {
		t.Fatal(err)
	}
	select {
	case <-generated:
	case <-time.After(2 * time.Second):
		t.Fatal("unread completion did not reach generation")
	}
	select {
	case <-finished:
	case <-time.After(2 * time.Second):
		t.Fatalf("unread JSON response retained the generation slot (%d occupied)", len(s.slots))
	}
	if len(s.slots) != 0 || !strings.Contains(logs.String(), "error_code=response_write_failed") {
		t.Fatalf("expected a failed write and a released slot, slots=%d logs=%q", len(s.slots), logs.String())
	}
	resp, data := postServerRequest(t, srv, validChatBody)
	var completion serverCompletion
	if err := json.Unmarshal([]byte(data), &completion); err != nil || resp.StatusCode != 200 ||
		len(completion.Choices) != 1 || completion.Choices[0].Message.Content != " 兔\n\"好\" " {
		t.Fatalf("next ordinary request got HTTP %d %q (%v)", resp.StatusCode, data, err)
	}
}

// Small socket writes make the unread TCP window fill even on loopback stacks
// that can queue a single multi-megabyte write before reporting backpressure.
type testChunkedResponseWriter struct {
	http.ResponseWriter
}

func (w testChunkedResponseWriter) Unwrap() http.ResponseWriter { return w.ResponseWriter }

func (w testChunkedResponseWriter) Write(data []byte) (int, error) {
	written := 0
	for written < len(data) {
		end := min(written+4096, len(data))
		n, err := w.ResponseWriter.Write(data[written:end])
		written += n
		if err != nil {
			return written, err
		}
		if written != end {
			return written, io.ErrShortWrite
		}
	}
	return written, nil
}

func TestServerContextBudgetBoundary(t *testing.T) {
	s := newTestChatServer(t, t.Context(), func(_ context.Context, _ *model.GPT, _ *tokenizer.Tokenizer, prefix []int, opts generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		if len(prefix)+opts.MaxTokens != 4096 || prefix[0] != tokenizer.BOS {
			t.Fatalf("expected the whole prefix and exact budget, got %d + %d", len(prefix), opts.MaxTokens)
		}
		return generate.GenerationResult{FinishReason: "length", PromptTokens: len(prefix), CompletionTokens: 1}, emit(" 兔 ")
	})
	p := s.models["test-rabbit"]
	prefix, err := data.BuildChatPrefix(p.tokenizer, p.persona, []data.Message{{Role: "user", Content: "你好"}})
	if err != nil {
		t.Fatal(err)
	}
	fit := recordChat(s, addChatFields(fmt.Sprintf(`"max_completion_tokens":%d`, 4096-len(prefix))))
	if fit.Code != 200 || !strings.Contains(fit.Body.String(), `"content":" 兔 "`) {
		t.Fatalf("exact fit did not preserve content: HTTP %d %s", fit.Code, fit.Body)
	}
	overflow := recordChat(s, addChatFields(fmt.Sprintf(`"max_tokens":%d,"stream":true`, 4096-len(prefix)+1)))
	requireServerError(t, overflow, 400, "context_length_exceeded")
}

func TestServerRoutesAuthAndReadiness(t *testing.T) {
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	s := newTestChatServer(t, ctx, nil)
	s.apiKey = "local-test-secret"
	router := s.router()
	for _, test := range []struct {
		path, key, contains string
		status              int
	}{
		{"/", "", "TinyGPT", 200},
		{"/styles.css", "", ":root", 200},
		{"/app.js", "", "postChat", 200},
		{"/healthz", "", "\"status\":\"ok\"", 200},
		{"/readyz", "", "\"status\":\"ready\"", 200},
		{"/v1/models", "", "invalid_api_key", 401},
		{"/v1/models", "wrong", "invalid_api_key", 401},
		{"/v1/models", "local-test-secret", "test-rabbit", 200},
		{"/v1/responses", "", "route_not_found", 404},
		{"/v1/models/", "", "route_not_found", 404},
		{"/web/app.js", "", "404", 404},
	} {
		req := httptest.NewRequest(http.MethodGet, test.path, nil)
		req.Header.Set("Authorization", "Bearer "+test.key)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != test.status || !strings.Contains(rec.Body.String(), test.contains) {
			t.Errorf("%s got HTTP %d (%d bytes), expected %d and %q", test.path, rec.Code, rec.Body.Len(), test.status, test.contains)
		}
	}
	cancel()
	rec := httptest.NewRecorder()
	router.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/readyz", nil))
	requireServerError(t, rec, 503, "server_unavailable")
}

func TestServerSSEFirstContentThenCancelReleasesSlot(t *testing.T) {
	gate := make(chan struct{})
	cancelled := make(chan error, 1)
	s := newTestChatServer(t, t.Context(), func(ctx context.Context, _ *model.GPT, _ *tokenizer.Tokenizer, prefix []int, _ generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		if err := emit("第一块"); err != nil {
			return generate.GenerationResult{}, err
		}
		select {
		case <-ctx.Done():
			cancelled <- ctx.Err()
			return generate.GenerationResult{PromptTokens: len(prefix), CompletionTokens: 1}, ctx.Err()
		case <-gate:
			return generate.GenerationResult{FinishReason: "stop", PromptTokens: len(prefix), CompletionTokens: 1}, nil
		}
	})
	srv := httptest.NewServer(s.router())
	defer srv.Close()
	defer close(gate)
	client := srv.Client()
	client.Timeout = 3 * time.Second
	req, err := http.NewRequest(http.MethodPost, srv.URL+"/v1/chat/completions", strings.NewReader(addChatFields(`"stream":true`)))
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := client.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 || !strings.HasPrefix(resp.Header.Get("Content-Type"), "text/event-stream") {
		t.Fatalf("unexpected SSE response: %s %s", resp.Status, resp.Header.Get("Content-Type"))
	}
	reader := bufio.NewReader(resp.Body)
	for _, want := range []string{`"role":"assistant"`, `"content":"第一块"`} {
		line, err := reader.ReadString('\n')
		if err != nil || !strings.HasPrefix(line, "data: ") || !strings.Contains(line, want) {
			t.Fatalf("first frames while generator waits: got %q (%v), want %s", line, err, want)
		}
		if line, err := reader.ReadString('\n'); line != "\n" || err != nil {
			t.Fatalf("missing SSE data frame delimiter: %q (%v)", line, err)
		}
	}
	requireServerError(t, recordChat(s, validChatBody), 429, "server_busy")
	if err := resp.Body.Close(); err != nil {
		t.Fatal(err)
	}
	select {
	case err := <-cancelled:
		if !errors.Is(err, context.Canceled) {
			t.Fatalf("generator did not see client cancellation: %v", err)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("network disconnect did not cancel generator")
	}
	deadline := time.After(2 * time.Second)
	for len(s.slots) != 0 {
		select {
		case <-deadline:
			t.Fatal("cancelled request retained generation slot")
		case <-time.After(time.Millisecond):
		}
	}
}
