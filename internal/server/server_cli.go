package server

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"syscall"
	"time"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/training"

	"github.com/gin-gonic/gin"
)

func ServeCommand(args []string) error {
	flags := flag.NewFlagSet("serve", flag.ContinueOnError)
	addr := flags.String("addr", "127.0.0.1:8080", "HTTP listen address")
	path := flags.String("model", data.DefaultChatCheckpoint, "chat checkpoint path")
	modelID := flags.String("model-id", "tinygpt-rabbit", "public model alias")
	personaPath := flags.String("persona", "data/persona/rabbit.json", "chat persona JSON")
	maxConcurrent := flags.Int("concurrency", 1, "maximum concurrent generations (1–64)")
	requestTimeout := flags.Duration("request-timeout", 2*time.Minute, "maximum request generation time")
	writeTimeout := flags.Duration("write-timeout", 15*time.Second, "maximum time to write and flush a completion or SSE frame")
	key := flags.String("api-key", "", "optional local Bearer key (defaults to TINYGPT_API_KEY)")
	voiceExecutable := flags.String("voice-worker", "", "optional CPU speech worker executable")
	voiceConfig := flags.String("voice-config", "", "CPU speech worker JSON configuration")
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return nil
		}
		return err
	}
	if flags.NArg() != 0 {
		return errors.New("serve accepts flags only")
	}
	if *modelID == "" || strings.TrimSpace(*modelID) != *modelID || strings.ContainsAny(*modelID, "\r\n\t") {
		return errors.New("serve requires a nonempty model ID without surrounding space or control characters")
	}
	if *maxConcurrent < 1 || *maxConcurrent > 64 || *requestTimeout <= 0 || *writeTimeout <= 0 {
		return errors.New("serve requires concurrency in [1,64] and positive timeouts")
	}
	if *key == "" {
		*key = os.Getenv("TINYGPT_API_KEY")
	}
	if strings.TrimSpace(*key) != *key || strings.ContainsAny(*key, "\r\n\t ") {
		return errors.New("serve Bearer key must contain no whitespace")
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	model, err := LoadServerModel(*path, *personaPath)
	if err != nil {
		return err
	}
	if ctx.Err() != nil {
		return nil
	}
	logger := slog.New(slog.NewTextHandler(os.Stderr, nil))
	app := &chatServer{
		ctx: ctx, models: map[string]serverModel{*modelID: model}, apiKey: *key,
		slots: make(chan struct{}, *maxConcurrent), logger: logger,
		requestTimeout: *requestTimeout, writeTimeout: *writeTimeout,
	}
	if *voiceExecutable != "" {
		backend, closeWorker, voiceErr := startVoiceWorker(ctx, *voiceExecutable, *voiceConfig)
		if voiceErr != nil {
			logger.Error("CPU voice unavailable; text chat remains ready", "error", voiceErr)
			app.voiceUnavailable = "CPU 语音运行时启动失败，请检查服务日志。"
		} else {
			defer closeWorker()
			app.voice = newVoiceService(backend)
		}
	} else {
		app.voiceUnavailable = "尚未配置本地 CPU 语音运行时。"
	}
	gin.SetMode(gin.ReleaseMode)
	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		return err
	}
	httpServer := &http.Server{
		Handler: app.router(), ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout: 30 * time.Second, IdleTimeout: time.Minute,
	}
	logger.Info("TinyGPT listening", "address", listener.Addr().String(), "model", *modelID, "context", model.model.Config.Context, "concurrency", *maxConcurrent)
	done := make(chan error, 1)
	go func() { done <- httpServer.Serve(listener) }()
	select {
	case err := <-done:
		if errors.Is(err, http.ErrServerClosed) {
			return nil
		}
		return err
	case <-ctx.Done():
		shutdown, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		if err := httpServer.Shutdown(shutdown); err != nil {
			_ = httpServer.Close()
			return fmt.Errorf("graceful shutdown: %w", err)
		}
		err := <-done
		if !errors.Is(err, http.ErrServerClosed) {
			return err
		}
		return nil
	}
}

func LoadServerModel(path, personaPath string) (serverModel, error) {
	persona, err := data.LoadPersona(personaPath)
	if err != nil {
		return serverModel{}, fmt.Errorf("load chat persona: %w", err)
	}
	gpt, tok, err := training.LoadCheckpoint(path)
	if err != nil {
		return serverModel{}, fmt.Errorf("load chat checkpoint: %w", err)
	}
	line, ok := tok.SingleRuneID('\n')
	if !ok {
		return serverModel{}, errors.New("chat checkpoint requires a newline token for the reply boundary")
	}
	// Requests stay capped at serverMaxContext; this only widens which checkpoints may be loaded.
	if gpt.Config.Context > serverModelMaxContext {
		return serverModel{}, fmt.Errorf("chat checkpoint context exceeds %d tokens", serverModelMaxContext)
	}
	prefix, err := data.BuildChatPrefix(tok, persona, []data.Message{{Role: "user", Content: "问"}})
	if err != nil {
		return serverModel{}, fmt.Errorf("encode chat template: %w", err)
	}
	if len(prefix) >= gpt.Config.Context {
		return serverModel{}, errors.New("chat checkpoint context has no room for an answer using this persona")
	}
	personaPrefix, err := data.BuildChatPersonaPrefix(tok, persona)
	if err != nil {
		return serverModel{}, fmt.Errorf("encode chat persona: %w", err)
	}
	personaCache := model.NewDecoder(gpt)
	for _, id := range personaPrefix {
		if _, err := personaCache.Next(id); err != nil {
			return serverModel{}, fmt.Errorf("prefill chat persona: %w", err)
		}
	}
	return serverModel{
		model: gpt, tokenizer: tok, persona: persona, stopToken: line, created: time.Now().Unix(),
		personaPrefix: personaPrefix, personaCache: personaCache, conversation: &conversationCache{},
	}, nil
}
