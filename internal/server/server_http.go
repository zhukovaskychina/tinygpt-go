package server

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	_ "embed"
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"

	"github.com/gin-gonic/gin"
)

//go:embed web/index.html
var serverIndex []byte

//go:embed web/styles.css
var serverStyles []byte

//go:embed web/app.js
var serverScript []byte

//go:embed web/generation-metrics.js
var serverMetricsScript []byte

//go:embed web/voice.js
var serverVoiceScript []byte

//go:embed web/voice-audio.js
var serverVoiceAudio []byte

//go:embed web/audio-worklet.js
var serverAudioWorklet []byte

//go:embed web/voice.css
var serverVoiceStyles []byte

//go:embed web/debug.js
var serverDebugScript []byte

//go:embed web/forward-animation.js
var serverForwardAnimation []byte

//go:embed web/neural-network.js
var serverNeuralNetwork []byte

type serverGenerate func(context.Context, *model.GPT, *tokenizer.Tokenizer, []int, generate.GenerationOptions, func(string) error) (generate.GenerationResult, error)

type serverModel struct {
	model         *model.GPT
	tokenizer     *tokenizer.Tokenizer
	persona       data.Persona
	stopToken     int
	created       int64
	personaPrefix []int
	personaCache  *model.Decoder
	conversation  *conversationCache
}

type conversationCache struct {
	mu      sync.Mutex
	tokens  []int
	decoder *model.Decoder
}

func (c *conversationCache) get(prefix []int) (*model.Decoder, int) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.decoder == nil || len(prefix) <= len(c.tokens) || !slices.Equal(prefix[:len(c.tokens)], c.tokens) {
		return nil, 0
	}
	return c.decoder, len(c.tokens)
}

func (c *conversationCache) set(tokens []int, decoder *model.Decoder) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.tokens = slices.Clone(tokens)
	c.decoder = decoder
}

func (m serverModel) prefillCallback(prefix []int) func(*model.Decoder) {
	if m.conversation == nil {
		return nil
	}
	return func(d *model.Decoder) { m.conversation.set(prefix, d) }
}

type chatServer struct {
	voice            *voiceService
	voiceUnavailable string
	ctx              context.Context
	models           map[string]serverModel
	apiKey           string
	slots            chan struct{}
	requestTimeout   time.Duration
	writeTimeout     time.Duration
	generate         serverGenerate
	logger           *slog.Logger
}

func (s *chatServer) router() *gin.Engine {
	router := gin.New()
	router.RedirectTrailingSlash = false
	router.Use(gin.CustomRecoveryWithWriter(io.Discard, func(c *gin.Context, _ any) {
		problem := apiProblem(http.StatusInternalServerError, "internal_error", "An internal server error occurred.", "")
		s.logger.Error("http handler panic", "request_id", c.Writer.Header().Get("X-Request-ID"), "error_code", problem.Error.Code)
		if !c.Writer.Written() {
			writeServerProblem(c, problem)
		} else if strings.HasPrefix(c.Writer.Header().Get("Content-Type"), "text/event-stream") && c.Request.Context().Err() == nil {
			stream := newServerSSE(c, serverResponseMeta{}, false, s.writeTimeout)
			_ = stream.json(problem.serverErrorResponse)
		}
		c.Abort()
	}))
	router.GET("/", serveEmbedded("text/html; charset=utf-8", serverIndex))
	router.GET("/styles.css", serveEmbedded("text/css; charset=utf-8", serverStyles))
	router.GET("/app.js", serveEmbedded("text/javascript; charset=utf-8", serverScript))
	router.GET("/generation-metrics.js", serveEmbedded("text/javascript; charset=utf-8", serverMetricsScript))
	router.GET("/voice.js", serveEmbedded("text/javascript; charset=utf-8", serverVoiceScript))
	router.GET("/voice-audio.js", serveEmbedded("text/javascript; charset=utf-8", serverVoiceAudio))
	router.GET("/audio-worklet.js", serveEmbedded("text/javascript; charset=utf-8", serverAudioWorklet))
	router.GET("/voice.css", serveEmbedded("text/css; charset=utf-8", serverVoiceStyles))
	router.GET("/debug.js", serveEmbedded("text/javascript; charset=utf-8", serverDebugScript))
	router.GET("/forward-animation.js", serveEmbedded("text/javascript; charset=utf-8", serverForwardAnimation))
	router.GET("/neural-network.js", serveEmbedded("text/javascript; charset=utf-8", serverNeuralNetwork))
	router.GET("/healthz", func(c *gin.Context) { c.JSON(http.StatusOK, gin.H{"status": "ok"}) })
	router.GET("/readyz", func(c *gin.Context) {
		if !s.ready() {
			writeServerProblem(c, unavailableProblem())
			return
		}
		c.JSON(http.StatusOK, gin.H{"status": "ready"})
	})
	v1 := router.Group("/v1", s.authorize)
	v1.GET("/models", s.listModels)
	v1.GET("/debug/model", s.debugModel)
	v1.POST("/debug/trace", s.debugTrace)
	v1.POST("/debug/trace/stream", s.debugTraceStream)
	v1.POST("/chat/completions", s.complete)
	v1.GET("/voice/status", s.voiceStatus)
	v1.POST("/voice/sessions", s.voiceCreate)
	// Browser WebSockets authenticate with an expiring one-use ticket.
	router.GET("/v1/voice/stream", s.voiceStream)
	router.NoRoute(func(c *gin.Context) {
		if c.Request.URL.Path == "/v1" || strings.HasPrefix(c.Request.URL.Path, "/v1/") {
			writeServerProblem(c, apiProblem(http.StatusNotFound, "route_not_found", "This API route does not exist.", ""))
			return
		}
		c.String(http.StatusNotFound, "404 page not found")
	})
	return router
}

func serveEmbedded(contentType string, data []byte) gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Header("Cache-Control", "no-cache")
		c.Header("X-Content-Type-Options", "nosniff")
		c.Data(http.StatusOK, contentType, data)
	}
}

func (s *chatServer) ready() bool {
	return s.ctx.Err() == nil && len(s.models) > 0
}

func unavailableProblem() *serverProblem {
	return apiProblem(http.StatusServiceUnavailable, "server_unavailable", "The model service is unavailable.", "")
}

func writeServerProblem(c *gin.Context, problem *serverProblem) {
	c.AbortWithStatusJSON(problem.status, problem.serverErrorResponse)
}

func (s *chatServer) authorize(c *gin.Context) {
	if s.apiKey == "" {
		return
	}
	scheme, supplied, ok := strings.Cut(c.GetHeader("Authorization"), " ")
	expectedHash, suppliedHash := sha256.Sum256([]byte(s.apiKey)), sha256.Sum256([]byte(supplied))
	if !ok || !strings.EqualFold(scheme, "Bearer") || subtle.ConstantTimeCompare(expectedHash[:], suppliedHash[:]) != 1 {
		c.Header("WWW-Authenticate", "Bearer")
		writeServerProblem(c, apiProblem(http.StatusUnauthorized, "invalid_api_key", "A valid local Bearer key is required.", ""))
	}
}

func (s *chatServer) listModels(c *gin.Context) {
	if !s.ready() {
		writeServerProblem(c, unavailableProblem())
		return
	}
	ids := make([]string, 0, len(s.models))
	for id := range s.models {
		ids = append(ids, id)
	}
	slices.Sort(ids)
	models := make([]gin.H, 0, len(ids))
	for _, id := range ids {
		models = append(models, gin.H{"id": id, "object": "model", "created": s.models[id].created, "owned_by": "local"})
	}
	c.JSON(http.StatusOK, gin.H{"object": "list", "data": models})
}

func (s *chatServer) complete(c *gin.Context) {
	start := time.Now()
	meta := serverResponseMeta{ID: "chatcmpl-" + rand.Text(), Object: "chat.completion", Created: start.Unix()}
	c.Header("X-Request-ID", meta.ID)
	c.Header("Cache-Control", "no-store")
	ctx, cancel := context.WithTimeout(c.Request.Context(), s.requestTimeout)
	defer cancel()
	unregister := context.AfterFunc(s.ctx, cancel)
	defer unregister()

	var result generate.GenerationResult
	var firstContent time.Time
	errorCode := ""
	defer func() {
		firstLatency := int64(-1)
		if !firstContent.IsZero() {
			firstLatency = firstContent.Sub(start).Milliseconds()
		}
		s.logger.Info("chat completion", "request_id", meta.ID, "model", meta.Model,
			"first_content_ms", firstLatency, "prompt_tokens", result.PromptTokens,
			"completion_tokens", result.CompletionTokens, "duration_ms", time.Since(start).Milliseconds(),
			"finish_reason", result.FinishReason, "error_code", errorCode)
	}()
	fail := func(problem *serverProblem) {
		errorCode = problem.Error.Code
		if c.Request.Context().Err() == nil {
			writeServerProblem(c, problem)
		}
	}
	if !s.ready() {
		fail(unavailableProblem())
		return
	}
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, serverMaxBody)
	body, err := io.ReadAll(c.Request.Body)
	if err != nil {
		var tooLarge *http.MaxBytesError
		if errors.As(err, &tooLarge) {
			fail(apiProblem(http.StatusBadRequest, "request_too_large", "The request body must be at most 1 MiB.", ""))
		} else {
			fail(invalidRequest("The request body could not be read.", ""))
		}
		return
	}
	request, problem := parseServerRequest(body)
	if problem != nil {
		fail(problem)
		return
	}
	model, ok := s.models[request.model]
	if !ok {
		fail(apiProblem(http.StatusNotFound, "model_not_found", "The requested model is not loaded.", "model"))
		return
	}
	meta.Model = request.model
	prefix, err := data.BuildChatPrefix(model.tokenizer, model.persona, request.messages)
	if err != nil {
		fail(apiProblem(http.StatusBadRequest, "unsupported_input", "The model tokenizer cannot encode the supplied messages.", "messages"))
		return
	}
	result.PromptTokens = len(prefix)
	if model.conversation != nil {
		if cache, n := model.conversation.get(prefix); cache != nil {
			request.options.PrefixCache = cache
			request.options.PrefixLen = n
		}
		request.options.OnPrefill = model.prefillCallback(prefix)
	}
	if request.options.PrefixCache == nil && model.personaCache != nil && len(model.personaPrefix) > 0 && len(prefix) >= len(model.personaPrefix) && slices.Equal(prefix[:len(model.personaPrefix)], model.personaPrefix) {
		request.options.PrefixCache = model.personaCache
		request.options.PrefixLen = len(model.personaPrefix)
	}
	if len(prefix) > model.model.Config.Context-request.options.MaxTokens {
		fail(apiProblem(http.StatusBadRequest, "context_length_exceeded", "The message history and requested output exceed this model's context.", "messages"))
		return
	}
	if err := ctx.Err(); err != nil {
		fail(s.generationProblem(err))
		return
	}
	select {
	case s.slots <- struct{}{}:
		defer func() { <-s.slots }()
	default:
		fail(apiProblem(http.StatusTooManyRequests, "server_busy", "The model is busy. Retry after the active generation finishes.", ""))
		return
	}
	if err := ctx.Err(); err != nil {
		fail(s.generationProblem(err))
		return
	}
	request.options.StopTokenID = model.stopToken

	var stream *serverSSE
	if request.stream {
		stream = newServerSSE(c, meta, request.includeUsage, s.writeTimeout)
		if err := stream.start(); err != nil {
			errorCode = "stream_write_failed"
			cancel()
			if !c.Writer.Written() {
				fail(apiProblem(http.StatusInternalServerError, errorCode, "Could not start the response stream.", ""))
			}
			return
		}
	}
	var text strings.Builder
	writeFailed := false
	emit := func(delta string) error {
		if err := ctx.Err(); err != nil {
			return err
		}
		if stream != nil {
			if err := stream.content(delta); err != nil {
				writeFailed = true
				cancel()
				return err
			}
		} else {
			text.WriteString(delta)
		}
		if firstContent.IsZero() && delta != "" {
			firstContent = time.Now()
		}
		return nil
	}
	runGenerate := s.generate
	if runGenerate == nil {
		runGenerate = generate.GenerateStream
	}
	generationStarted := time.Now()
	var lastMetric time.Time
	if stream != nil && request.includeMetrics {
		request.options.OnProgress = func(sampled int) error {
			now := time.Now()
			if !lastMetric.IsZero() && now.Sub(lastMetric) < 100*time.Millisecond {
				return nil
			}
			lastMetric = now
			if err := stream.metrics(generationMetrics(sampled, now.Sub(generationStarted), false)); err != nil {
				writeFailed = true
				cancel()
				return err
			}
			return nil
		}
	}
	result, err = runGenerate(ctx, model.model, model.tokenizer, prefix, request.options, emit)
	generationElapsed := time.Since(generationStarted)
	if err == nil {
		err = ctx.Err()
	}
	if err == nil && result.FinishReason != "stop" && result.FinishReason != "length" {
		err = errors.New("invalid generation finish reason")
	}
	if writeFailed {
		errorCode = "stream_write_failed"
		return
	}
	if c.Request.Context().Err() != nil {
		errorCode = "client_disconnected"
		return
	}
	if err != nil {
		problem := s.generationProblem(err)
		if stream == nil {
			fail(problem)
		} else {
			errorCode = problem.Error.Code
			if err := stream.json(problem.serverErrorResponse); err != nil {
				errorCode = "stream_write_failed"
			}
		}
		return
	}
	if stream != nil {
		if request.includeMetrics {
			if err := stream.metrics(generationMetrics(result.CompletionTokens, generationElapsed, true)); err != nil {
				errorCode = "stream_write_failed"
				cancel()
				return
			}
		}
		if err := stream.finish(result); err != nil {
			errorCode = "stream_write_failed"
			cancel()
		}
		return
	}
	payload, err := json.Marshal(serverCompletion{
		serverResponseMeta: meta,
		Choices: []serverCompletionChoice{{
			Index: 0, Message: data.Message{Role: "assistant", Content: text.String()}, FinishReason: result.FinishReason,
		}},
		Usage: usageFromGeneration(result),
	})
	if err != nil {
		fail(apiProblem(http.StatusInternalServerError, "response_encoding_failed", "Could not encode the completion response.", ""))
		return
	}
	c.Header("Content-Type", "application/json; charset=utf-8")
	c.Header("Content-Length", strconv.Itoa(len(payload)))
	if err := newServerResponseWriter(c.Writer, s.writeTimeout).write(string(payload)); err != nil {
		errorCode = "response_write_failed"
		if !c.Writer.Written() && c.Request.Context().Err() == nil {
			c.Header("Content-Length", "")
			fail(apiProblem(http.StatusInternalServerError, errorCode, "Could not start writing the completion response.", ""))
		}
	}
}

func (s *chatServer) generationProblem(err error) *serverProblem {
	if s.ctx.Err() != nil {
		return unavailableProblem()
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return apiProblem(http.StatusServiceUnavailable, "generation_timeout", "The request exceeded the generation time limit.", "")
	}
	return apiProblem(http.StatusInternalServerError, "generation_failed", "The local model could not complete generation.", "")
}
