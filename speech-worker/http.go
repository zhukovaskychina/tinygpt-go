package main

import (
	"context"
	"crypto/subtle"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"log"
	"math"
	"net/http"
	"strconv"
	"strings"
	"sync/atomic"
	"time"
	"unicode/utf8"
)

const (
	inputRate      = 16000
	window         = 512
	maxSamples     = 30 * inputRate
	streamDeadline = 5 * time.Second
	inputDeadline  = 15 * time.Second
)

type detector interface {
	reset()
	feed([]float32)
	speech() bool
	next() []float32
	flush()
}

type worker struct {
	token                         string
	rate                          int
	vad                           detector
	recognize                     func([]float32) (string, error)
	generate                      func(string, func([]float32) bool) bool
	listening, decoding, speaking chan struct{}
}

func (w *worker) routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(rw http.ResponseWriter, _ *http.Request) {
		rw.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(rw).Encode(struct {
			Rate       int  `json:"sample_rate"`
			ListenBusy bool `json:"listen_busy"`
		}{w.rate, len(w.listening) != 0})
	})
	mux.HandleFunc("POST /listen", w.listen)
	mux.HandleFunc("POST /synthesize", w.synthesize)
	return http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		if subtle.ConstantTimeCompare([]byte(r.Header.Get("Authorization")), []byte("Bearer "+w.token)) != 1 {
			http.Error(rw, "unauthorized", http.StatusUnauthorized)
			return
		}
		mux.ServeHTTP(rw, r)
	})
}

type event struct {
	Type      string `json:"type"`
	Utterance uint64 `json:"utterance"`
	Text      string `json:"text,omitempty"`
	Message   string `json:"message,omitempty"`
}

type utterance struct {
	id      uint64
	samples []float32
}

func acquire(slot chan struct{}) bool {
	select {
	case slot <- struct{}{}:
		return true
	default:
		return false
	}
}

func (w *worker) listen(rw http.ResponseWriter, r *http.Request) {
	if r.ContentLength >= 0 && r.ContentLength%2 != 0 {
		http.Error(rw, "unaligned PCM16 request", http.StatusBadRequest)
		return
	}
	if !acquire(w.listening) {
		http.Error(rw, "another listen session is active", http.StatusTooManyRequests)
		return
	}
	defer func() { <-w.listening }()
	control := http.NewResponseController(rw)
	if err := control.EnableFullDuplex(); err != nil {
		http.Error(rw, "full duplex unavailable", http.StatusInternalServerError)
		return
	}
	if strings.EqualFold(r.Header.Get("Expect"), "100-continue") {
		rw.WriteHeader(http.StatusContinue)
	}
	rw.Header().Set("Content-Type", "application/x-ndjson")
	if err := flushResponse(control); err != nil {
		return
	}

	ctx, cancel := context.WithCancel(r.Context())
	events := make(chan event, 8)
	queue := make(chan utterance, 1)
	scanned := make(chan struct{})
	results := make(chan event)
	var latest atomic.Uint64
	w.vad.reset()
	go func() {
		defer close(scanned)
		defer close(queue)
		defer close(events)
		w.scan(ctx, r.Body, control, events, queue, &latest)
	}()
	go w.decode(ctx, queue, results, &latest)
	defer func() {
		cancel()
		// Interrupt a pending socket read before allowing the next session to reset VAD.
		_ = control.SetReadDeadline(time.Now())
		<-scanned
	}()

	encoder := json.NewEncoder(rw)
	var announced uint64
	var deferred *event
	write := func(e event) bool {
		_ = control.SetWriteDeadline(time.Now().Add(streamDeadline))
		return encoder.Encode(e) == nil && flushResponse(control) == nil
	}
	for events != nil || results != nil {
		select {
		case <-ctx.Done():
			return
		case e, ok := <-events:
			if !ok {
				events = nil
				continue
			}
			if !write(e) {
				return
			}
			if e.Type == "speech_start" {
				announced = e.Utterance
				if deferred != nil && deferred.Utterance <= announced {
					if deferred.Utterance == announced && announced == latest.Load() && !write(*deferred) {
						return
					}
					deferred = nil
				}
			}
		case e, ok := <-results:
			if !ok {
				results = nil
				continue
			}
			if e.Utterance != latest.Load() {
				continue
			}
			if e.Utterance > announced {
				deferred = &e
			} else if !write(e) {
				return
			}
		}
	}
}

func flushResponse(control *http.ResponseController) error {
	_ = control.SetWriteDeadline(time.Now().Add(streamDeadline))
	err := control.Flush()
	_ = control.SetWriteDeadline(time.Time{})
	return err
}

func (w *worker) scan(ctx context.Context, body io.Reader, control *http.ResponseController, events chan<- event, queue chan utterance, latest *atomic.Uint64) {
	var active uint64
	var frames int
	var discardFrames, quietFrames int
	send := func(e event) bool {
		select {
		case events <- e:
			return true
		case <-ctx.Done():
			return false
		}
	}
	finish := func() bool {
		for segment := w.vad.next(); segment != nil; segment = w.vad.next() {
			if active == 0 {
				continue
			}
			if len(segment) > maxSamples {
				if !send(event{Type: "error", Utterance: active, Message: "utterance exceeds 30 seconds"}) {
					return false
				}
			} else if len(segment) != 0 {
				task := utterance{active, segment}
				// Replace an obsolete queued item. Only this goroutine sends.
				select {
				case <-queue:
				default:
				}
				queue <- task
			}
			active, frames = 0, 0
		}
		return true
	}

	var raw [window * 2]byte
	var samples [window]float32
	for ctx.Err() == nil {
		_ = control.SetReadDeadline(time.Now().Add(inputDeadline))
		n, err := io.ReadFull(body, raw[:])
		if n%2 != 0 {
			send(event{Type: "error", Utterance: latest.Load(), Message: "unaligned PCM16 request"})
			return
		}
		if n > 0 {
			clear(samples[:])
			for i := 0; i < n/2; i++ {
				samples[i] = float32(int16(binary.LittleEndian.Uint16(raw[i*2:]))) / 32768
			}
			w.vad.feed(samples[:])
			if discardFrames > 0 {
				discardFrames += window
				for w.vad.next() != nil {
				}
				if w.vad.speech() {
					quietFrames = 0
				} else {
					quietFrames += window
				}
				// A fresh detector needs time to recognize continuing speech.
				// Only sustained quiet reopens the utterance gate.
				if quietFrames >= inputRate {
					discardFrames, quietFrames = 0, 0
					w.vad.reset()
				} else if discardFrames > maxSamples {
					discardFrames, quietFrames = window, 0
					w.vad.reset()
				}
			} else if w.vad.speech() {
				if active == 0 {
					active = latest.Add(1)
					if !send(event{Type: "speech_start", Utterance: active}) {
						return
					}
				}
				frames += window
				if frames > maxSamples {
					if !send(event{Type: "error", Utterance: active, Message: "utterance exceeds 30 seconds"}) {
						return
					}
					// Drop native buffering for arbitrarily long input.
					w.vad.reset()
					active, frames, discardFrames = 0, 0, window

				}
			}
			if !finish() {
				return
			}
		}
		switch {
		case errors.Is(err, io.EOF), errors.Is(err, io.ErrUnexpectedEOF):
			w.vad.flush()
			finish()
			return
		case err != nil:
			if ctx.Err() == nil {
				send(event{Type: "error", Utterance: latest.Load(), Message: "reading PCM stream failed"})
			}
			return
		}
	}
}

func (w *worker) decode(ctx context.Context, queue <-chan utterance, results chan<- event, latest *atomic.Uint64) {
	defer close(results)
	for {
		var task utterance
		select {
		case <-ctx.Done():
			return
		case next, ok := <-queue:
			if !ok {
				return
			}
			task = next
		}
		select {
		case <-ctx.Done():
			return
		case w.decoding <- struct{}{}:
		}
		if ctx.Err() != nil || task.id != latest.Load() {
			<-w.decoding
			continue
		}
		text, err := w.recognize(task.samples)
		<-w.decoding
		if ctx.Err() != nil || task.id != latest.Load() {
			continue
		}
		e := event{Type: "transcript", Utterance: task.id, Text: strings.TrimSpace(text)}
		if err != nil || e.Text == "" {
			e = event{Type: "error", Utterance: task.id, Message: "speech recognition returned no transcript"}
		}
		select {
		case <-ctx.Done():
			return
		case results <- e:
		}
	}
}

func (w *worker) synthesize(rw http.ResponseWriter, r *http.Request) {
	control := http.NewResponseController(rw)
	_ = control.SetReadDeadline(time.Now().Add(inputDeadline))
	var body struct {
		Text string `json:"text"`
	}
	decode := json.NewDecoder(http.MaxBytesReader(rw, r.Body, 8192))
	decode.DisallowUnknownFields()
	err := decode.Decode(&body)
	var trailing any
	if err != nil || decode.Decode(&trailing) != io.EOF || strings.TrimSpace(body.Text) == "" ||
		!utf8.ValidString(body.Text) || strings.ContainsRune(body.Text, 0) || utf8.RuneCountInString(body.Text) > 512 {
		http.Error(rw, "provide text with 1 to 512 characters", http.StatusBadRequest)
		return
	}
	if !acquire(w.speaking) {
		http.Error(rw, "speech synthesis is busy", http.StatusTooManyRequests)
		return
	}
	defer func() { <-w.speaking }()
	wrote, failed := false, false
	ok := w.generate(body.Text, func(samples []float32) bool {
		if r.Context().Err() != nil || failed {
			return false
		}
		if len(samples) == 0 {
			return true
		}
		if !wrote {
			rw.Header().Set("X-Audio-Sample-Rate", strconv.Itoa(w.rate))
			rw.Header().Set("Content-Type", "application/octet-stream")
			wrote = true
		}
		for len(samples) > 0 {
			if r.Context().Err() != nil {
				return false
			}
			n := min(len(samples), 2048)
			buffer := pcm16(samples[:n])
			_ = control.SetWriteDeadline(time.Now().Add(streamDeadline))
			if _, err := rw.Write(buffer); err != nil || flushResponse(control) != nil {
				failed = true
				return false
			}
			samples = samples[n:]
		}
		return true
	})
	if r.Context().Err() == nil && !failed && (!ok || !wrote) {
		if wrote {
			log.Print("synthesis failed after producing audio")
			panic(http.ErrAbortHandler)
		}
		http.Error(rw, "speech synthesis produced no audio", http.StatusUnprocessableEntity)
	}
}

func pcm16(samples []float32) []byte {
	result := make([]byte, len(samples)*2)
	for i, sample := range samples {
		clamped := min(32767, max(-32768, math.Round(float64(sample)*32768)))
		binary.LittleEndian.PutUint16(result[i*2:], uint16(int16(clamped)))
	}
	return result
}
