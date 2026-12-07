package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

type signalDetector struct {
	on      bool
	segment []float32
}

func (d *signalDetector) reset() { *d = signalDetector{} }
func (d *signalDetector) feed(samples []float32) {
	speech := samples[0] != 0
	if d.on && !speech {
		d.segment = []float32{0.5}
	}
	d.on = speech
}
func (d *signalDetector) speech() bool { return d.on }
func (d *signalDetector) flush() {
	if d.on {
		d.feed([]float32{0})
	}
}
func (d *signalDetector) next() []float32 {
	segment := d.segment
	d.segment = nil
	return segment
}

func stubWorker() *worker {
	return &worker{
		token: "test-token", rate: 24000, vad: &signalDetector{},
		listening: make(chan struct{}, 1), decoding: make(chan struct{}, 1), speaking: make(chan struct{}, 1),
		recognize: func([]float32) (string, error) { return "hello", nil },
		generate:  func(_ string, send func([]float32) bool) bool { return send([]float32{-2, 0.5, 2}) },
	}
}

func request(t *testing.T, method, url string, body io.Reader, auth bool) *http.Response {
	t.Helper()
	req, err := http.NewRequest(method, url, body)
	if err != nil {
		t.Fatal(err)
	}
	if auth {
		req.Header.Set("Authorization", "Bearer test-token")
	}
	if strings.HasSuffix(url, "/listen") {
		req.Header.Set("Expect", "100-continue")
	}
	res, err := (&http.Client{Timeout: 5 * time.Second}).Do(req)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { res.Body.Close() })
	return res
}

func TestAuthenticatedRoutesAndSynthesis(t *testing.T) {
	w := stubWorker()
	server := httptest.NewServer(w.routes())
	defer server.Close()
	for _, path := range []string{"/healthz", "/listen", "/synthesize"} {
		if res := request(t, "GET", server.URL+path, nil, false); res.StatusCode != 401 {
			t.Fatalf("unauthorized response for %s: %s", path, res.Status)
		}
	}
	res := request(t, "GET", server.URL+"/healthz", nil, true)
	health, _ := io.ReadAll(res.Body)
	if res.StatusCode != 200 || string(health) != "{\"sample_rate\":24000,\"listen_busy\":false}\n" {
		t.Fatalf("health response: %s %q", res.Status, health)
	}
	for _, body := range []string{"{}", "{\"text\":\"hi\",\"model\":\"not-supported\"}", "{\"text\":\"hi\"}{}", "{\"text\":\"\\u0000\"}", "{\"text\":\"" + strings.Repeat("x", 513) + "\"}"} {
		if res := request(t, "POST", server.URL+"/synthesize", strings.NewReader(body), true); res.StatusCode != 400 {
			t.Fatalf("invalid synthesis response: %s", res.Status)
		}
	}
	w.speaking <- struct{}{}
	if res := request(t, "POST", server.URL+"/synthesize", strings.NewReader("{\"text\":\"hi\"}"), true); res.StatusCode != 429 {
		t.Fatalf("busy synthesis response: %s", res.Status)
	}
	<-w.speaking
	res = request(t, "POST", server.URL+"/synthesize", strings.NewReader("{\"text\":\"hi\"}"), true)
	raw, err := io.ReadAll(res.Body)
	if err != nil || res.StatusCode != 200 || res.Header.Get("X-Audio-Sample-Rate") != "24000" ||
		res.Header.Get("Content-Type") != "application/octet-stream" ||
		!bytes.Equal(raw, []byte{0, 128, 0, 64, 255, 127}) {
		t.Fatalf("synthesis response: %s %v %x %v", res.Status, res.Header, raw, err)
	}
}

func readEvent(t *testing.T, d *json.Decoder, kind string, id uint64) event {
	t.Helper()
	var e event
	if err := d.Decode(&e); err != nil || e.Type != kind || e.Utterance != id {
		t.Fatalf("expected %s/%d, got %+v (%v)", kind, id, e, err)
	}
	return e
}

func TestListenFullDuplexAndASRSupersession(t *testing.T) {
	w := stubWorker()
	started, release := make(chan struct{}), make(chan struct{})
	defer func() {
		select {
		case <-release:
		default:
			close(release)
		}
	}()
	w.recognize = func(samples []float32) (string, error) {
		select {
		case <-started:
		default:
			close(started)
			<-release
		}
		return "hello", nil
	}
	server := httptest.NewServer(w.routes())
	defer server.Close()
	reader, writer := io.Pipe()
	defer writer.Close()
	res := request(t, "POST", server.URL+"/listen", reader, true)
	if res.StatusCode != 200 || res.Header.Get("Content-Type") != "application/x-ndjson" {
		t.Fatalf("headers before upload: %s %v", res.Status, res.Header)
	}
	d := json.NewDecoder(res.Body)
	speech := make([]byte, window*2)
	speech[0] = 1
	silence := make([]byte, window*2)
	write := func(buf []byte) {
		t.Helper()
		if _, err := writer.Write(buf); err != nil {
			t.Fatal(err)
		}
	}
	write(speech[:1])
	write(speech[1:])
	readEvent(t, d, "speech_start", 1)
	write(silence)
	select {
	case <-started:
	case <-time.After(time.Second):
		t.Fatal("recognizer did not start")
	}
	write(speech)
	readEvent(t, d, "speech_start", 2)
	busy := request(t, "GET", server.URL+"/healthz", nil, true)
	status, err := io.ReadAll(busy.Body)
	if err != nil || !bytes.Contains(status, []byte("\"listen_busy\":true")) {
		t.Fatalf("listen occupancy: %q (%v)", status, err)
	}
	if res := request(t, "POST", server.URL+"/listen", http.NoBody, true); res.StatusCode != 429 {
		t.Fatalf("busy listen response: %s", res.Status)
	}
	write(silence)
	close(release)
	if e := readEvent(t, d, "transcript", 2); e.Text != "hello" {
		t.Fatalf("unexpected transcript: %+v", e)
	}
}

func TestOversizeUtteranceWaitsForSilence(t *testing.T) {
	w := stubWorker()
	server := httptest.NewServer(w.routes())
	defer server.Close()
	speech := make([]byte, window*2)
	speech[0] = 1
	silence := make([]byte, window*2)
	var body bytes.Buffer
	for i := 0; i < maxSamples/window+50; i++ {
		body.Write(speech)
	}
	for i := 0; i <= inputRate/window; i++ {
		body.Write(silence)
	}
	body.Write(speech)
	body.Write(silence)
	res := request(t, "POST", server.URL+"/listen", &body, true)
	d := json.NewDecoder(res.Body)
	readEvent(t, d, "speech_start", 1)
	readEvent(t, d, "error", 1)
	readEvent(t, d, "speech_start", 2)
	readEvent(t, d, "transcript", 2)
}

func TestSynthesisCallbackStopsAfterClientCancellation(t *testing.T) {
	w := stubWorker()
	stopped := make(chan struct{})
	w.generate = func(_ string, write func([]float32) bool) bool {
		defer close(stopped)
		deadline := time.Now().Add(4 * time.Second)
		for time.Now().Before(deadline) {
			if !write([]float32{0.5}) {
				return false
			}
			time.Sleep(10 * time.Millisecond)
		}
		t.Error("synthesis callback did not observe cancellation")
		return true
	}
	server := httptest.NewServer(w.routes())
	defer server.Close()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, server.URL+"/synthesize", strings.NewReader("{\"text\":\"hi\"}"))
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Authorization", "Bearer test-token")
	res, err := (&http.Client{Timeout: 5 * time.Second}).Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	var chunk [2]byte
	if _, err := io.ReadFull(res.Body, chunk[:]); err != nil {
		t.Fatal(err)
	}
	cancel()
	select {
	case <-stopped:
	case <-time.After(time.Second):
		t.Fatal("synthesis callback remained active after cancellation")
	}
}
