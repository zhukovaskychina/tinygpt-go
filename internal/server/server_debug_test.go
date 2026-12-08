package server

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"testing"
	"time"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func debugRequest(s *chatServer, method, path, body string) *httptest.ResponseRecorder {
	rec := httptest.NewRecorder()
	s.router().ServeHTTP(rec, httptest.NewRequest(method, path, strings.NewReader(body)))
	return rec
}

func TestDebugMetadataAndTrace(t *testing.T) {
	s := newTestChatServer(t, context.Background(), nil)
	meta := debugRequest(s, "GET", "/v1/debug/model?model=test-rabbit", "")
	if meta.Code != 200 || !strings.Contains(meta.Body.String(), `"head_dim":4`) {
		t.Fatalf("metadata: %d %s", meta.Code, meta.Body.String())
	}
	rec := debugRequest(s, "POST", "/v1/debug/trace", validChatBody)
	if rec.Code != 200 {
		t.Fatalf("trace: %d %s", rec.Code, rec.Body.String())
	}
	var response debugTraceResponse
	if err := json.Unmarshal(rec.Body.Bytes(), &response); err != nil {
		t.Fatal(err)
	}
	m := s.models["test-rabbit"]
	prefix, _ := data.BuildChatPrefix(m.tokenizer, m.persona, []data.Message{{Role: "user", Content: "你好"}})
	if len(response.Tokens) != len(prefix) || response.Trace.Position != len(prefix)-1 || len(response.Logits) != m.tokenizer.Size() {
		t.Fatal("wrong trace shape")
	}
	if len(response.Sequence) != len(prefix) {
		t.Fatal("sequence snapshots missing")
	}
	for pos, point := range response.Sequence {
		if len(point.Embedding) != m.model.Config.Dim || len(point.Blocks) != m.model.Config.Layers || len(point.FinalNorm) != m.model.Config.Dim {
			t.Fatalf("sequence shape mismatch at %d", pos)
		}
	}
	last := response.Sequence[len(prefix)-1]
	if !slices.Equal(last.Embedding, response.Trace.Embedding) || !slices.Equal(last.FinalNorm, response.Trace.FinalNorm) {
		t.Fatal("sequence last position differs from detailed trace")
	}
	for layer, values := range last.Blocks {
		if !slices.Equal(values, response.Trace.Blocks[layer].Output) {
			t.Fatal("layer output mismatch")
		}
	}
	var emitted string
	_, err := generate.GenerateStream(context.Background(), m.model, m.tokenizer, prefix, generate.GenerationOptions{MaxTokens: 1, Temperature: 0, StopTokenID: m.stopToken}, func(s string) error { emitted += s; return nil })
	if err != nil {
		t.Fatal(err)
	}
	if response.NextToken.Stops && emitted != "" {
		t.Fatal("stop token emitted")
	}
	if !response.NextToken.Stops && response.NextToken.Text != emitted {
		t.Fatalf("debug next token %q differs from chat %q", response.NextToken.Text, emitted)
	}
	sum := 0.0
	for _, p := range response.Probabilities {
		sum += p
	}
	if sum < .999999 || sum > 1.000001 {
		t.Fatal("raw softmax does not sum to one")
	}
}

func TestDebugBoundaries(t *testing.T) {
	s := newTestChatServer(t, context.Background(), nil)
	for _, body := range []string{
		`{"model":"missing","messages":[{"role":"user","content":"你好"}]}`,
		`{"model":"test-rabbit","messages":[{"role":"user","content":"` + strings.Repeat("你", 256) + `"}]}`,
		`{"model":"test-rabbit","messages":null}`,
		`{"model":"test-rabbit","model":"test-rabbit","messages":[]}`,
		`{"model":"test-rabbit","messages":[{"role":"user","content":"你好"}],"stream":true}`,
	} {
		rec := debugRequest(s, "POST", "/v1/debug/trace", body)
		if rec.Code < 400 || rec.Code >= 500 {
			t.Fatalf("invalid body: %d %s", rec.Code, rec.Body.String())
		}
	}
	s.slots <- struct{}{}
	requireServerError(t, debugRequest(s, "POST", "/v1/debug/trace", validChatBody), 429, "server_busy")
	<-s.slots
	s.apiKey = "test-key"
	requireServerError(t, debugRequest(s, "GET", "/v1/debug/model?model=test-rabbit", ""), http.StatusUnauthorized, "invalid_api_key")
	requireServerError(t, debugRequest(s, "POST", "/v1/debug/trace", validChatBody), http.StatusUnauthorized, "invalid_api_key")
	s.apiKey = ""
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	s.ctx = ctx
	requireServerError(t, debugRequest(s, "POST", "/v1/debug/trace", validChatBody), 503, "server_unavailable")
}

func TestDebugUsesChatBudgetForByteFallback(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	m := s.models["test-rabbit"]
	tok, err := tokenizer.ProtocolTokenizer(m.tokenizer)
	if err != nil {
		t.Fatal(err)
	}
	m.tokenizer = tok
	m.model, err = model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 1)
	if err != nil {
		t.Fatal(err)
	}
	for i := range m.model.FinalGamma {
		m.model.FinalGamma[i].Data = 0
		m.model.FinalBeta[i].Data = 1
	}
	byteID := tok.ByteBase() + 0xe4
	for _, row := range m.model.Head {
		for _, value := range row {
			value.Data = 0
		}
		row[byteID].Data = 1
		row[tok.ID('你')].Data = .5
	}
	s.models["test-rabbit"] = m
	rec := debugRequest(s, "POST", "/v1/debug/trace", validChatBody)
	var result debugTraceResponse
	if rec.Code != 200 || json.Unmarshal(rec.Body.Bytes(), &result) != nil {
		t.Fatalf("%d %s", rec.Code, rec.Body.String())
	}
	if result.NextToken.ID != byteID || result.SamplingBudget != 128 {
		t.Fatalf("debug must allow a multibyte start with the chat's 128-token budget: %+v", result.NextToken)
	}
}

func TestDebugEveryGeneratedTokenCanBeInspected(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	m := s.models["test-rabbit"]
	for i := range m.model.FinalGamma {
		m.model.FinalGamma[i].Data = 0
		m.model.FinalBeta[i].Data = 1
	}
	for _, row := range m.model.Head {
		for _, v := range row {
			v.Data = 0
		}
		row[m.tokenizer.ID('你')].Data = 1
	}
	m.model.ResetInferenceWeights()
	s.models["test-rabbit"] = m
	body := strings.TrimSuffix(validChatBody, "}") + `,"step":2}`
	rec := debugRequest(s, "POST", "/v1/debug/trace", body)
	var response debugTraceResponse
	if rec.Code != 200 || json.Unmarshal(rec.Body.Bytes(), &response) != nil {
		t.Fatalf("%d %s", rec.Code, rec.Body.String())
	}
	if len(response.Generation) != 128 || response.GeneratedText != strings.Repeat("你", 128) || response.FinishReason != "length" || response.OutputIndex != 2 {
		t.Fatal("incomplete output trace")
	}
	prefix, _ := data.BuildChatPrefix(m.tokenizer, m.persona, []data.Message{{Role: "user", Content: "你好"}})
	if len(response.Tokens) != len(prefix)+2 || response.NextToken.Text != "你" || response.Trace.Position != len(prefix)+1 {
		t.Fatal("selected token prefix does not include exactly the earlier generated tokens")
	}
	for _, row := range m.model.Head {
		row[m.tokenizer.ID('你')].Data = 0
		row[tokenizer.EOS].Data = 1
	}
	m.model.ResetInferenceWeights()
	s.models["test-rabbit"] = m
	rec = debugRequest(s, "POST", "/v1/debug/trace", validChatBody)
	if json.Unmarshal(rec.Body.Bytes(), &response) != nil || len(response.Generation) != 1 || !response.Generation[0].Stops || response.FinishReason != "stop" || response.GeneratedText != "" {
		t.Fatal("EOS step missing")
	}
	requireServerError(t, debugRequest(s, "POST", "/v1/debug/trace", body), 400, "debug_step_out_of_range")
}

func TestDebugWriteDeadlineReleasesSlot(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	m := s.models["test-rabbit"]
	var err error
	m.model, err = model.NewGPT(model.Config{VocabSize: m.tokenizer.Size(), Context: 4096, Dim: 64, Heads: 4, Layers: 6, Fused: true}, 1)
	if err != nil {
		t.Fatal(err)
	}
	s.models["test-rabbit"] = m
	s.writeTimeout = 150 * time.Millisecond
	finished := make(chan struct{})
	router := s.router()
	srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		router.ServeHTTP(testChunkedResponseWriter{w}, r)
		close(finished)
	}))
	srv.Config.ConnContext = func(ctx context.Context, conn net.Conn) context.Context {
		if err := conn.(*net.TCPConn).SetWriteBuffer(1024); err != nil {
			t.Error(err)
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
	if _, err := fmt.Fprintf(conn, "POST /v1/debug/trace HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s", len(validChatBody), validChatBody); err != nil {
		t.Fatal(err)
	}
	select {
	case <-finished:
	case <-time.After(3 * time.Second):
		t.Fatal("unread debug response retained the slot beyond its deadline")
	}
	if len(s.slots) != 0 {
		t.Fatal("debug slot was not released")
	}
}
