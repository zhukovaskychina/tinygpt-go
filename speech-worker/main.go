//go:build cgo

package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"time"

	sherpa "github.com/k2-fsa/sherpa-onnx-go/v2/sherpa_onnx"
)

type config struct {
	Provider    string   `json:"provider"`
	Threads     int      `json:"threads"`
	ASRModel    string   `json:"asr_model"`
	ASRTokens   string   `json:"asr_tokens"`
	VADModel    string   `json:"vad_model"`
	TTSModel    string   `json:"tts_model"`
	TTSVoices   string   `json:"tts_voices"`
	TTSTokens   string   `json:"tts_tokens"`
	TTSLexicons []string `json:"tts_lexicons"`
	TTSRules    []string `json:"tts_rules"`
	Speaker     int      `json:"speaker"`
}

func readConfig(path string) (config, error) {
	var cfg config
	file, err := os.Open(path)
	if err != nil {
		return cfg, err
	}
	defer file.Close()
	decoder := json.NewDecoder(io.LimitReader(file, 64*1024))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&cfg); err != nil {
		return cfg, err
	}
	var trailing any
	if decoder.Decode(&trailing) != io.EOF {
		return cfg, errors.New("expected one configuration object")
	}
	if cfg.Provider != "cpu" || cfg.Threads < 1 || cfg.Threads > 16 || cfg.Speaker < 0 || len(cfg.TTSLexicons) == 0 {
		return cfg, errors.New("configuration requires provider cpu, 1 to 16 threads, nonnegative speaker, and TTS lexicon")
	}
	paths := []*string{&cfg.ASRModel, &cfg.ASRTokens, &cfg.VADModel, &cfg.TTSModel, &cfg.TTSVoices, &cfg.TTSTokens}
	for i := range cfg.TTSLexicons {
		paths = append(paths, &cfg.TTSLexicons[i])
	}
	for i := range cfg.TTSRules {
		paths = append(paths, &cfg.TTSRules[i])
	}
	base, err := filepath.Abs(filepath.Dir(path))
	if err != nil {
		return cfg, err
	}
	for _, p := range paths {
		if *p == "" || strings.ContainsAny(*p, ",\x00") {
			return cfg, errors.New("invalid empty or comma-containing model path")
		}
		if !filepath.IsAbs(*p) {
			*p = filepath.Join(base, *p)
		}
		info, err := os.Stat(*p)
		if err != nil {
			return cfg, err
		}
		if !info.Mode().IsRegular() {
			return cfg, fmt.Errorf("expected a file: %s", *p)
		}
	}
	return cfg, nil
}

type nativeDetector struct{ *sherpa.VoiceActivityDetector }

func (d nativeDetector) reset()                 { d.Reset() }
func (d nativeDetector) feed(samples []float32) { d.AcceptWaveform(samples) }
func (d nativeDetector) speech() bool           { return d.IsSpeech() }
func (d nativeDetector) flush()                 { d.Flush() }
func (d nativeDetector) next() []float32 {
	if d.IsEmpty() {
		return nil
	}
	segment := d.Front()
	d.Pop()
	return segment.Samples
}

func run() error {
	path := flag.String("config", "", "worker JSON configuration file")
	addr := flag.String("addr", "127.0.0.1:0", "IPv4 or IPv6 loopback address and port")
	flag.Parse()
	token := os.Getenv("TINYGPT_VOICE_WORKER_TOKEN")
	if token == "" || strings.TrimSpace(token) != token || strings.ContainsAny(token, "\r\n") {
		return errors.New("missing or malformed TINYGPT_VOICE_WORKER_TOKEN")
	}
	host, _, err := net.SplitHostPort(*addr)
	if err != nil || !net.ParseIP(host).IsLoopback() {
		return errors.New("worker address must be a loopback IP with port")
	}
	cfg, err := readConfig(*path)
	if err != nil {
		return fmt.Errorf("worker configuration: %w", err)
	}
	asr := sherpa.NewOfflineRecognizer(&sherpa.OfflineRecognizerConfig{
		FeatConfig: sherpa.FeatureConfig{SampleRate: inputRate, FeatureDim: 80},
		ModelConfig: sherpa.OfflineModelConfig{
			SenseVoice: sherpa.OfflineSenseVoiceModelConfig{Model: cfg.ASRModel, Language: "zh", UseInverseTextNormalization: 1},
			Tokens:     cfg.ASRTokens, NumThreads: cfg.Threads, Provider: "cpu", ModelType: "sense_voice",
		},
		DecodingMethod: "greedy_search",
	})
	if asr == nil {
		return errors.New("could not load SenseVoice model")
	}
	vad := sherpa.NewVoiceActivityDetector(&sherpa.VadModelConfig{
		SampleRate: inputRate, NumThreads: 1, Provider: "cpu",
		SileroVad: sherpa.SileroVadModelConfig{
			Model: cfg.VADModel, Threshold: 0.5, MinSilenceDuration: 0.65,
			MinSpeechDuration: 0.16, WindowSize: window, MaxSpeechDuration: 31,
		},
	}, 32)
	if vad == nil {
		return errors.New("could not load Silero VAD model")
	}
	tts := sherpa.NewOfflineTts(&sherpa.OfflineTtsConfig{
		Model: sherpa.OfflineTtsModelConfig{
			Kokoro: sherpa.OfflineTtsKokoroModelConfig{
				Model: cfg.TTSModel, Voices: cfg.TTSVoices, Tokens: cfg.TTSTokens,
				Lexicon: strings.Join(cfg.TTSLexicons, ","), LengthScale: 1,
			},
			NumThreads: cfg.Threads, Provider: "cpu",
		},
		RuleFsts:        strings.Join(cfg.TTSRules, ","),
		MaxNumSentences: 1, SilenceScale: 0.2,
	})
	if tts == nil {
		return errors.New("could not load Kokoro model")
	}
	if cfg.Speaker >= tts.NumSpeakers() || tts.SampleRate() <= 0 {
		return errors.New("Kokoro speaker or sample rate out of range")
	}
	// Exercise the CPU graph before announcing readiness.
	warm := tts.Generate("你好。", cfg.Speaker, 1)
	if warm == nil || len(warm.Samples) == 0 || warm.SampleRate != tts.SampleRate() {
		return errors.New("Kokoro startup warm-up produced no playable audio")
	}
	// Models are process-owned. Shutdown may abandon a native call, so model
	// deletion must never race that call. Process exit reclaims native memory.
	w := &worker{
		token: token, rate: tts.SampleRate(), vad: nativeDetector{vad},
		listening: make(chan struct{}, 1), decoding: make(chan struct{}, 1), speaking: make(chan struct{}, 1),
		recognize: func(samples []float32) (string, error) {
			s := sherpa.NewOfflineStream(asr)
			if s == nil {
				return "", errors.New("could not create recognizer stream")
			}
			defer sherpa.DeleteOfflineStream(s)
			s.AcceptWaveform(inputRate, samples)
			asr.Decode(s)
			res := s.GetResult()
			if res == nil {
				return "", errors.New("missing recognition result")
			}
			return res.Text, nil
		},
		generate: func(text string, callback func([]float32) bool) bool {
			audio := tts.GenerateWithCallback(text, cfg.Speaker, 1, callback)
			return audio != nil && len(audio.Samples) > 0
		},
	}
	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		return err
	}
	defer listener.Close()
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	server := &http.Server{
		Handler: w.routes(), ReadHeaderTimeout: 5 * time.Second,
		IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16 * 1024,
		BaseContext: func(net.Listener) context.Context { return ctx },
	}
	if err := json.NewEncoder(os.Stdout).Encode(struct {
		URL string `json:"url"`
	}{"http://" + listener.Addr().String()}); err != nil {
		return err
	}
	done := make(chan error, 1)
	go func() { done <- server.Serve(listener) }()
	select {
	case err := <-done:
		return err
	case <-ctx.Done():
		drain, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		defer cancel()
		if err := server.Shutdown(drain); err != nil {
			return server.Close()
		}
		return nil
	}
}

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}
