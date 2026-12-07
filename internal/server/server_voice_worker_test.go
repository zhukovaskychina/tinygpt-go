package server

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestVoiceWorkerPCMReassemblyAndAuthorization(t *testing.T) {
	expected := []byte{1, 2, 3, 4, 5, 6}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer local" {
			t.Error("missing worker auth")
		}
		var input map[string]string
		if err := json.NewDecoder(r.Body).Decode(&input); err != nil || input["text"] != "你好" {
			t.Error("wrong synthesis input")
		}
		w.Header().Set("X-Audio-Sample-Rate", "24000")
		w.WriteHeader(200)
		for _, b := range expected {
			_, _ = w.Write([]byte{b})
			w.(http.Flusher).Flush()
		}
	}))
	defer srv.Close()
	b := &voiceWorkerClient{url: srv.URL, token: "local", http: srv.Client()}
	var got []byte
	if err := b.Synthesize(t.Context(), "你好", func(p []byte, rate int) error {
		if rate != 24000 || len(p)%2 != 0 {
			t.Error("bad samples")
		}
		got = append(got, p...)
		return nil
	}); err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(got, expected) {
		t.Fatalf("PCM corruption: %v", got)
	}
}
func TestVoiceWorkerListenReceivesBeforeUploadEnds(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "GET" {
			_, _ = io.WriteString(w, `{"listen_busy":false}`)
			return
		}
		if err := http.NewResponseController(w).EnableFullDuplex(); err != nil {
			t.Error(err)
		}
		w.Header().Set("Content-Type", "application/x-ndjson")
		if r.Header.Get("Expect") == "100-continue" {
			w.WriteHeader(http.StatusContinue)
		}
		w.WriteHeader(200)
		w.(http.Flusher).Flush()
		buf := make([]byte, 2)
		if _, err := io.ReadFull(r.Body, buf); err != nil {
			return
		}
		_, _ = io.WriteString(w, "{\"type\":\"speech_start\",\"utterance\":1}\n")
		w.(http.Flusher).Flush()
		_, _ = io.Copy(io.Discard, r.Body)
	}))
	defer srv.Close()
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	r, w := io.Pipe()
	defer r.Close()
	defer w.Close()
	backend := &voiceWorkerClient{url: srv.URL, token: "local", http: srv.Client()}
	got := make(chan struct{}, 1)
	done := make(chan error, 1)
	go func() {
		done <- backend.Listen(ctx, r, func(e voiceWorkerEvent) error { got <- struct{}{}; return nil })
	}()
	go func() { _, _ = w.Write([]byte{1, 2}) }()
	select {
	case <-got:
	case <-time.After(time.Second):
		t.Fatal("response blocked until microphone upload ended")
	}
	cancel()
	_ = w.Close()
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("listener did not cancel")
	}
}
func TestVoiceSentenceBoundariesPreserveText(t *testing.T) {
	original := "你好朋友。今天是十二月，我们一起学习。下一句没有标点"
	var s voiceSentences
	var got []string
	for _, r := range original {
		got = append(got, s.push(string(r), false)...)
	}
	got = append(got, s.push("", true)...)
	if len(got) < 2 || !bytes.Equal([]byte(original), []byte(joinVoiceSentences(got))) {
		t.Fatalf("segmentation changed text %q", got)
	}
}
func joinVoiceSentences(parts []string) string {
	var b bytes.Buffer
	for _, s := range parts {
		b.WriteString(s)
	}
	return b.String()
}

func TestVoicePacingCannotAccumulateCreditsDuringNativeStall(t *testing.T) {
	now := time.Unix(100, 0)
	p := voicePacer{}
	for i := 0; i < 4; i++ {
		if d := p.delay(now, 2400, 24000); d > 0 {
			t.Fatalf("initial lead %v", d)
		}
	}
	later := now.Add(20 * time.Second)
	for i := 0; i < 4; i++ {
		if d := p.delay(later, 2400, 24000); d > 0 {
			t.Fatalf("first 400ms %v", d)
		}
	}
	if d := p.delay(later, 2400, 24000); d != 0 {
		t.Fatalf("lead boundary %v", d)
	}
	if d := p.delay(later, 2400, 24000); d != 100*time.Millisecond {
		t.Fatalf("unbounded catch-up: %v", d)
	}
}

func TestVoiceWorkerListenRetriesBusyWithoutConsumingMicrophone(t *testing.T) {
	count := 0
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "GET" {
			count++
			_, _ = io.WriteString(w, fmt.Sprintf(`{"listen_busy":%t}`, count == 1))
			return
		}
		_ = http.NewResponseController(w).EnableFullDuplex()
		if r.Header.Get("Expect") == "100-continue" {
			w.WriteHeader(http.StatusContinue)
		}
		w.WriteHeader(200)
		w.(http.Flusher).Flush()
		got := make([]byte, 2)
		if _, err := io.ReadFull(r.Body, got); err != nil || !bytes.Equal(got, []byte{9, 8}) {
			t.Errorf("microphone damaged on busy retry: %v %v", got, err)
			return
		}
		_, _ = io.WriteString(w, "{\"type\":\"speech_start\",\"utterance\":1}\n")
		w.(http.Flusher).Flush()
	}))
	defer srv.Close()
	client := &voiceWorkerClient{url: srv.URL, token: "x", http: srv.Client()}
	r, w := io.Pipe()
	defer r.Close()
	defer w.Close()
	go func() { _, _ = w.Write([]byte{9, 8}) }()
	var events int
	ctx, cancel := context.WithTimeout(t.Context(), 2*time.Second)
	defer cancel()
	_ = client.Listen(ctx, r, func(voiceWorkerEvent) error { events++; cancel(); return context.Canceled })
	if events != 1 || count != 2 {
		t.Fatalf("busy retry events=%d requests=%d", events, count)
	}
}

func TestVoiceListenerHealthCannotOutliveHandoffDeadline(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { <-r.Context().Done() }))
	defer srv.Close()
	c := &voiceWorkerClient{url: srv.URL, token: "x", http: srv.Client()}
	ctx, cancel := context.WithTimeout(t.Context(), 5*time.Second)
	defer cancel()
	start := time.Now()
	err := c.Listen(ctx, bytes.NewReader(nil), func(voiceWorkerEvent) error { return nil })
	if err == nil || time.Since(start) > 3500*time.Millisecond {
		t.Fatalf("health exceeded handoff deadline: %v %v", time.Since(start), err)
	}
}
