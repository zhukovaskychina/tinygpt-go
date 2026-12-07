package server

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/coder/websocket"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

type testVoiceBackend struct {
	events chan voiceWorkerEvent
	delay  time.Duration
	synth  func(context.Context, string, func([]byte, int) error) error
}

func (b *testVoiceBackend) Listen(ctx context.Context, r io.Reader, emit func(voiceWorkerEvent) error) error {
	if b.delay > 0 {
		timer := time.NewTimer(b.delay)
		defer timer.Stop()
		select {
		case <-timer.C:
		case <-ctx.Done():
			return ctx.Err()
		}
	}
	go func() { _, _ = io.Copy(io.Discard, r) }()
	for {
		select {
		case <-ctx.Done():
			return ctx.Err()
		case e := <-b.events:
			if err := emit(e); err != nil {
				return err
			}
		}
	}
}
func (b *testVoiceBackend) Synthesize(ctx context.Context, text string, emit func([]byte, int) error) error {
	if b.synth != nil {
		return b.synth(ctx, text, emit)
	}
	return emit(make([]byte, 480), 24000)
}
func newVoiceTestServer(t *testing.T) (*chatServer, *testVoiceBackend, *httptest.Server) {
	t.Helper()
	b := &testVoiceBackend{events: make(chan voiceWorkerEvent, 16)}
	s := newTestChatServer(t, t.Context(), func(ctx context.Context, m *model.GPT, tok *tokenizer.Tokenizer, prefix []int, o generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		err := emit("你好朋友。")
		return generate.GenerationResult{PromptTokens: len(prefix), CompletionTokens: 5, FinishReason: "stop"}, err
	})
	s.voice = newVoiceService(b)
	srv := httptest.NewServer(s.router())
	t.Cleanup(srv.Close)
	return s, b, srv
}
func voiceTicket(t *testing.T, srv *httptest.Server) string {
	t.Helper()
	res, err := http.Post(srv.URL+"/v1/voice/sessions", "application/json", strings.NewReader(`{"model":"test-rabbit","messages":[]}`))
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	var got struct {
		Ticket string `json:"ticket"`
	}
	if err := json.NewDecoder(res.Body).Decode(&got); err != nil {
		t.Fatal(err)
	}
	if res.StatusCode != 200 || got.Ticket == "" {
		t.Fatalf("ticket status %d: %+v", res.StatusCode, got)
	}
	return got.Ticket
}
func voiceDial(t *testing.T, srv *httptest.Server, ticket string) *websocket.Conn {
	t.Helper()
	ctx, cancel := context.WithTimeout(t.Context(), 4*time.Second)
	defer cancel()
	c, _, err := websocket.Dial(ctx, strings.Replace(srv.URL, "http:", "ws:", 1)+"/v1/voice/stream?ticket="+ticket, &websocket.DialOptions{HTTPHeader: http.Header{"Origin": {srv.URL}}})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { c.CloseNow() })
	return c
}
func voiceUntil(t *testing.T, c *websocket.Conn, kind string) voiceEvent {
	t.Helper()
	ctx, cancel := context.WithTimeout(t.Context(), 3*time.Second)
	defer cancel()
	for {
		typ, data, err := c.Read(ctx)
		if err != nil {
			t.Fatalf("waiting for %s: %v", kind, err)
		}
		if typ == websocket.MessageBinary {
			if len(data) < 16 || string(data[:4]) != "TGVA" {
				t.Fatalf("bad PCM frame %x", data)
			}
			continue
		}
		var e voiceEvent
		if err := json.Unmarshal(data, &e); err != nil {
			t.Fatal(err)
		}
		if e.Type == "error" {
			t.Fatalf("voice error: %s", e.Message)
		}
		if e.Type == kind {
			return e
		}
	}
}
func TestVoiceDisabledAndTicketAuthorization(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	rec := httptest.NewRecorder()
	s.router().ServeHTTP(rec, httptest.NewRequest("GET", "/v1/voice/status", nil))
	if rec.Code != 200 || !bytes.Contains(rec.Body.Bytes(), []byte(`"enabled":false`)) {
		t.Fatalf("disabled status %d %s", rec.Code, rec.Body)
	}
	s.apiKey = "secret"
	rec = httptest.NewRecorder()
	s.router().ServeHTTP(rec, httptest.NewRequest("POST", "/v1/voice/sessions", strings.NewReader(`{"model":"test-rabbit"}`)))
	if rec.Code != 401 {
		t.Fatalf("unauthed %d", rec.Code)
	}
}
func TestVoiceTicketSingleUseAndExactOrigin(t *testing.T) {
	_, _, srv := newVoiceTestServer(t)
	ticket := voiceTicket(t, srv)
	u := strings.Replace(srv.URL, "http:", "ws:", 1) + "/v1/voice/stream?ticket=" + ticket
	_, res, err := websocket.Dial(t.Context(), u, &websocket.DialOptions{HTTPHeader: http.Header{"Origin": {"https://evil.invalid"}}})
	if err == nil || res.StatusCode != 403 {
		t.Fatalf("foreign origin accepted: %v", err)
	}
	c := voiceDial(t, srv, ticket)
	voiceUntil(t, c, "ready")
	_, res, err = websocket.Dial(t.Context(), u, &websocket.DialOptions{HTTPHeader: http.Header{"Origin": {srv.URL}}})
	if err == nil || res.StatusCode != 401 {
		t.Fatalf("ticket replay accepted: %v status %+v", err, res)
	}
}
func TestVoiceAutomaticTurnsRequirePlaybackBeforeHistory(t *testing.T) {
	s, b, srv := newVoiceTestServer(t)
	var prompts atomic.Int32
	s.generate = func(ctx context.Context, m *model.GPT, tok *tokenizer.Tokenizer, prefix []int, o generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		n := prompts.Add(1)
		if n == 2 {
			p, _ := tok.DecodeStrict(prefix)
			if strings.Count(p, "答：") != 2 {
				t.Errorf("second turn missing committed history: %q", p)
			}
		}
		err := emit("你好朋友。")
		return generate.GenerationResult{FinishReason: "stop", CompletionTokens: 5}, err
	}
	c := voiceDial(t, srv, voiceTicket(t, srv))
	voiceUntil(t, c, "ready")
	for n := uint32(1); n <= 2; n++ {
		b.events <- voiceWorkerEvent{Type: "speech_start", Utterance: int64(n)}
		e := voiceUntil(t, c, "speech_start")
		if e.TurnID != n {
			t.Fatalf("turn=%d want %d", e.TurnID, n)
		}
		b.events <- voiceWorkerEvent{Type: "transcript", Utterance: int64(n), Text: "你好"}
		voiceUntil(t, c, "transcript")
		voiceUntil(t, c, "audio_done")
		payload, _ := json.Marshal(voiceCommand{Type: "played", TurnID: n})
		if err := c.Write(t.Context(), websocket.MessageText, payload); err != nil {
			t.Fatal(err)
		}
		voiceUntil(t, c, "turn_done")
	}
	if prompts.Load() != 2 {
		t.Fatalf("generations %d", prompts.Load())
	}
}
func TestVoiceNewSpeechInterruptsOldTurnAndStaleTranscript(t *testing.T) {
	_, b, srv := newVoiceTestServer(t)
	cancelled := make(chan struct{})
	b.synth = func(ctx context.Context, _ string, emit func([]byte, int) error) error {
		if err := emit(make([]byte, 480), 24000); err != nil {
			return err
		}
		<-ctx.Done()
		close(cancelled)
		return ctx.Err()
	}
	c := voiceDial(t, srv, voiceTicket(t, srv))
	voiceUntil(t, c, "ready")
	b.events <- voiceWorkerEvent{Type: "speech_start", Utterance: 1}
	voiceUntil(t, c, "speech_start")
	b.events <- voiceWorkerEvent{Type: "transcript", Utterance: 1, Text: "你好"}
	voiceUntil(t, c, "answer_done")
	b.events <- voiceWorkerEvent{Type: "speech_start", Utterance: 2}
	voiceUntil(t, c, "speech_start")
	select {
	case <-cancelled:
	case <-time.After(time.Second):
		t.Fatal("old native request not canceled")
	}
	b.events <- voiceWorkerEvent{Type: "transcript", Utterance: 1, Text: "你好"}
	if err := c.Write(t.Context(), websocket.MessageBinary, make([]byte, 3)); err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(t.Context(), time.Second)
	defer cancel()
	for {
		_, _, err := c.Read(ctx)
		if err != nil {
			if websocket.CloseStatus(err) != websocket.StatusPolicyViolation {
				t.Fatalf("bad input close: %v", err)
			}
			break
		}
	}
}

func TestVoiceEmptyAnswerCannotCompleteHistory(t *testing.T) {
	s, b, srv := newVoiceTestServer(t)
	s.generate = func(context.Context, *model.GPT, *tokenizer.Tokenizer, []int, generate.GenerationOptions, func(string) error) (generate.GenerationResult, error) {
		return generate.GenerationResult{FinishReason: "stop"}, nil
	}
	c := voiceDial(t, srv, voiceTicket(t, srv))
	voiceUntil(t, c, "ready")
	b.events <- voiceWorkerEvent{Type: "speech_start", Utterance: 1}
	voiceUntil(t, c, "speech_start")
	b.events <- voiceWorkerEvent{Type: "transcript", Utterance: 1, Text: "你好"}
	ctx, cancel := context.WithTimeout(t.Context(), time.Second)
	defer cancel()
	for {
		typ, p, err := c.Read(ctx)
		if err != nil {
			t.Fatal(err)
		}
		if typ != websocket.MessageText {
			continue
		}
		var e voiceEvent
		_ = json.Unmarshal(p, &e)
		if e.Type == "audio_done" {
			t.Fatal("empty answer was treated as spoken completion")
		}
		if e.Type == "error" {
			return
		}
	}
}

func TestVoiceMicrophoneRemainsBoundedButSurvivesListenerHandoff(t *testing.T) {
	_, b, srv := newVoiceTestServer(t)
	b.delay = 2 * time.Second
	c := voiceDial(t, srv, voiceTicket(t, srv))
	voiceUntil(t, c, "ready")
	for i := 0; i < 90; i++ {
		if err := c.Write(t.Context(), websocket.MessageBinary, make([]byte, 640)); err != nil {
			t.Fatal(err)
		}
		time.Sleep(20 * time.Millisecond)
	}
	b.events <- voiceWorkerEvent{Type: "speech_start", Utterance: 1}
	voiceUntil(t, c, "speech_start")
}
