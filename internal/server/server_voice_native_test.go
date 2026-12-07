package server

import (
	"context"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/coder/websocket"
	"tinygpt/internal/data"
)

// Native CPU models are deliberately opt-in; default tests never download them.
func TestVoiceNativeCPURoundTrip(t *testing.T) {
	if os.Getenv("TINYGPT_VOICE_E2E") != "1" {
		t.Skip("set TINYGPT_VOICE_E2E=1 after scripts/prepare-voice.ps1")
	}
	const runtime = "out/voice-runtime"
	exe := filepath.Join(runtime, "bin/tinygpt-speech-worker.exe")
	if os.PathSeparator != '\\' {
		t.Skip("prepared native fixture currently targets Windows amd64")
	}
	ctx, cancel := context.WithTimeout(t.Context(), 90*time.Second)
	defer cancel()
	backend, closeWorker, err := startVoiceWorker(ctx, exe, filepath.Join(runtime, "worker-config.json"))
	if err != nil {
		t.Fatal(err)
	}
	defer closeWorker()
	s := newTestChatServer(t, ctx, nil)
	s.requestTimeout = 60 * time.Second
	actual, err := LoadServerModel(data.DefaultChatCheckpoint, "data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	s.models = map[string]serverModel{"test-rabbit": actual}
	s.voice = newVoiceService(backend)
	srv := httptest.NewServer(s.router())
	defer srv.Close()
	c := voiceDial(t, srv, voiceTicket(t, srv))
	defer c.CloseNow()
	voiceUntil(t, c, "ready")
	wav, err := os.ReadFile(filepath.Join(runtime, "models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17/test_wavs/zh.wav"))
	if err != nil {
		t.Fatal(err)
	}
	pcm, err := voiceFixturePCM(wav)
	if err != nil {
		t.Fatal(err)
	}
	started := time.Now()
	var events []voiceEvent
	var audio []byte
	audioRate := 0
	defer func() {
		dir := filepath.Join("out", "voice-verification", time.Now().Format("20060102-150405.000000"))
		if err := os.MkdirAll(dir, 0755); err != nil {
			t.Error(err)
			return
		}
		record := struct {
			StartedAt          string       `json:"started_at"`
			FinishedAt         string       `json:"finished_at"`
			PhysicalMicrophone bool         `json:"physical_microphone"`
			Passed             bool         `json:"passed"`
			Events             []voiceEvent `json:"events"`
			Rate               int          `json:"sample_rate"`
			AudioBytes         int          `json:"audio_bytes"`
		}{started.Format(time.RFC3339Nano), time.Now().Format(time.RFC3339Nano), false, !t.Failed(), events, audioRate, len(audio)}
		b, _ := json.MarshalIndent(record, "", "  ")
		_ = os.WriteFile(filepath.Join(dir, "native-roundtrip.json"), b, 0644)
		if len(audio) > 0 {
			_ = os.WriteFile(filepath.Join(dir, "reply.wav"), voiceFixtureWAV(audio, audioRate), 0644)
		}
		t.Logf("native CPU evidence: %s", dir)
	}()
	uploadCtx, stopUpload := context.WithCancel(ctx)
	defer stopUpload()
	go func() {
		// The source fixture contains speech and trailing silence. Keep streaming
		// silence afterwards, exactly as an enabled microphone would do.
		position := 0
		timer := time.NewTicker(20 * time.Millisecond)
		defer timer.Stop()
		for {
			select {
			case <-uploadCtx.Done():
				return
			case <-timer.C:
				frame := make([]byte, 640)
				if position < len(pcm) {
					n := copy(frame, pcm[position:])
					position += n
				}
				if err := c.Write(uploadCtx, websocket.MessageBinary, frame); err != nil {
					return
				}
			}
		}
	}()
	transcribed, generated := false, false
	for {
		kind, payload, err := c.Read(ctx)
		if err != nil {
			t.Fatal(err)
		}
		if kind == websocket.MessageBinary {
			if len(payload) < 18 || string(payload[:4]) != "TGVA" {
				t.Fatal("invalid native PCM frame")
			}
			audioRate = int(binary.LittleEndian.Uint32(payload[12:]))
			audio = append(audio, payload[16:]...)
			continue
		}
		var e voiceEvent
		if err := json.Unmarshal(payload, &e); err != nil {
			t.Fatal(err)
		}
		events = append(events, e)
		switch e.Type {
		case "error":
			t.Fatal(e.Message)
		case "transcript":
			transcribed = strings.TrimSpace(e.Text) != ""
			t.Logf("actual ASR: %q", e.Text)
		case "answer_delta":
			generated = generated || strings.TrimSpace(e.Text) != ""
		case "audio_done":
			if !transcribed || !generated || len(audio) == 0 || audioRate < 8000 {
				t.Fatal("native path missing ASR/model/audio output")
			}
			b, _ := json.Marshal(voiceCommand{Type: "played", TurnID: e.TurnID})
			if err := c.Write(ctx, websocket.MessageText, b); err != nil {
				t.Fatal(err)
			}
		case "turn_done":
			t.Logf("streamed %d PCM bytes at %d Hz in %v", len(audio), audioRate, time.Since(started))
			return
		}
	}
}

func voiceFixturePCM(wav []byte) ([]byte, error) {
	if len(wav) < 12 || string(wav[:4]) != "RIFF" || string(wav[8:12]) != "WAVE" {
		return nil, fmt.Errorf("fixture must be WAV")
	}
	formatOK := false
	for p := 12; p+8 <= len(wav); {
		size := int(binary.LittleEndian.Uint32(wav[p+4:]))
		if size < 0 || size > len(wav)-p-8 {
			return nil, fmt.Errorf("invalid WAV chunk")
		}
		body := wav[p+8 : p+8+size]
		if string(wav[p:p+4]) == "fmt " && len(body) >= 16 {
			formatOK = binary.LittleEndian.Uint16(body) == 1 && binary.LittleEndian.Uint16(body[2:]) == 1 && binary.LittleEndian.Uint32(body[4:]) == 16000 && binary.LittleEndian.Uint16(body[14:]) == 16
		}
		if string(wav[p:p+4]) == "data" {
			if !formatOK || len(body)%2 != 0 {
				return nil, fmt.Errorf("fixture must be PCM16 mono 16kHz")
			}
			return body, nil
		}
		p += 8 + size + size%2
	}
	return nil, fmt.Errorf("WAV fixture has no PCM")
}
func voiceFixtureWAV(pcm []byte, rate int) []byte {
	h := make([]byte, 44+len(pcm))
	copy(h, "RIFF")
	binary.LittleEndian.PutUint32(h[4:], uint32(36+len(pcm)))
	copy(h[8:], "WAVEfmt ")
	binary.LittleEndian.PutUint32(h[16:], 16)
	binary.LittleEndian.PutUint16(h[20:], 1)
	binary.LittleEndian.PutUint16(h[22:], 1)
	binary.LittleEndian.PutUint32(h[24:], uint32(rate))
	binary.LittleEndian.PutUint32(h[28:], uint32(rate*2))
	binary.LittleEndian.PutUint16(h[32:], 2)
	binary.LittleEndian.PutUint16(h[34:], 16)
	copy(h[36:], "data")
	binary.LittleEndian.PutUint32(h[40:], uint32(len(pcm)))
	copy(h[44:], pcm)
	return h
}
