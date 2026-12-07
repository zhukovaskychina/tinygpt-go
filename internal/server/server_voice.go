package server

import (
	"context"
	"crypto/rand"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"sync"
	"sync/atomic"
	"time"
	"tinygpt/internal/data"

	"github.com/coder/websocket"
	"github.com/gin-gonic/gin"
)

type voiceWorkerEvent struct {
	Type      string `json:"type"`
	Utterance int64  `json:"utterance"`
	Text      string `json:"text,omitempty"`
	Message   string `json:"message,omitempty"`
}
type voiceBackend interface {
	Listen(context.Context, io.Reader, func(voiceWorkerEvent) error) error
	Synthesize(context.Context, string, func([]byte, int) error) error
}
type voiceEvent struct {
	Type         string                   `json:"type"`
	SessionID    string                   `json:"session_id,omitempty"`
	TurnID       uint32                   `json:"turn_id,omitempty"`
	SampleRate   int                      `json:"sample_rate,omitempty"`
	Text         string                   `json:"text,omitempty"`
	Message      string                   `json:"message,omitempty"`
	FinishReason string                   `json:"finish_reason,omitempty"`
	Metrics      *serverGenerationMetrics `json:"metrics,omitempty"`
}
type voiceCommand struct {
	Type   string `json:"type"`
	TurnID uint32 `json:"turn_id,omitempty"`
	Muted  bool   `json:"muted,omitempty"`
	audio  []byte
}
type voiceTicketData struct {
	model    string
	messages []data.Message
	expires  time.Time
}
type voiceService struct {
	backend voiceBackend
	mu      sync.Mutex
	tickets map[string]voiceTicketData
	active  bool
}

func newVoiceService(b voiceBackend) *voiceService {
	return &voiceService{backend: b, tickets: make(map[string]voiceTicketData)}
}
func (s *chatServer) voiceStatus(c *gin.Context) {
	c.Header("Cache-Control", "no-store")
	enabled := s.voiceAvailable(c.Request.Context())
	message := s.voiceUnavailable
	if !enabled && message == "" {
		message = "CPU 语音进程当前不可用，请检查服务日志。"
	}
	c.JSON(http.StatusOK, gin.H{"enabled": enabled, "message": message})
}
func (s *chatServer) voiceAvailable(ctx context.Context) bool {
	if s.voice == nil || !s.ready() {
		return false
	}
	if worker, ok := s.voice.backend.(*voiceWorkerClient); ok {
		check, cancel := context.WithTimeout(ctx, time.Second)
		defer cancel()
		res, err := worker.request(check, "GET", "/healthz", nil)
		if err != nil {
			return false
		}
		defer res.Body.Close()
		return res.StatusCode == 200
	}
	return true
}
func (s *chatServer) voiceCreate(c *gin.Context) {
	c.Header("Cache-Control", "no-store")
	if !s.voiceAvailable(c.Request.Context()) {
		writeServerProblem(c, apiProblem(503, "voice_unavailable", "CPU voice runtime is not configured or ready.", ""))
		return
	}
	if !s.ready() {
		writeServerProblem(c, unavailableProblem())
		return
	}
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, serverMaxBody)
	body, err := io.ReadAll(c.Request.Body)
	if err != nil {
		writeServerProblem(c, invalidRequest("Could not read voice request.", ""))
		return
	}
	var raw struct {
		Model    string         `json:"model"`
		Messages []data.Message `json:"messages"`
	}
	if problem := decodeServerObject(body, &raw, "", "model", "messages"); problem != nil {
		writeServerProblem(c, problem)
		return
	}
	m, ok := s.models[raw.Model]
	if !ok {
		writeServerProblem(c, apiProblem(404, "model_not_found", "The requested model is not loaded.", "model"))
		return
	}
	if len(raw.Messages) > 126 || len(raw.Messages)%2 != 0 {
		writeServerProblem(c, invalidRequest("Voice history must contain at most 63 complete user/assistant pairs.", "messages"))
		return
	}
	// Reuse the text API's strict Unicode, duplicate-key and role validation.
	var object map[string]json.RawMessage
	if err := json.Unmarshal(body, &object); err != nil {
		writeServerProblem(c, invalidRequest("Invalid voice JSON.", ""))
		return
	}
	var history []json.RawMessage
	if b, exists := object["messages"]; exists {
		if err := json.Unmarshal(b, &history); err != nil {
			writeServerProblem(c, invalidRequest("Invalid voice history.", "messages"))
			return
		}
	}
	history = append(history, json.RawMessage(`{"role":"user","content":"语音"}`))
	valid, _ := json.Marshal(struct {
		Model    string            `json:"model"`
		Messages []json.RawMessage `json:"messages"`
	}{raw.Model, history})
	if _, problem := parseServerRequest(valid); problem != nil {
		writeServerProblem(c, problem)
		return
	}
	// Validate original JSON as well (re-marshalling must not conceal duplicate keys).
	if err := validateVoiceJSON(body); err != nil {
		writeServerProblem(c, invalidRequest("Invalid UTF-8 JSON or duplicate keys.", ""))
		return
	}
	prefix, err := data.BuildChatPrefix(m.tokenizer, m.persona, append(append([]data.Message{}, raw.Messages...), data.Message{Role: "user", Content: "语音"}))
	if err != nil || len(prefix) > m.model.Config.Context-128 {
		writeServerProblem(c, invalidRequest("Voice history leaves insufficient model context.", "messages"))
		return
	}
	v := s.voice
	v.mu.Lock()
	defer v.mu.Unlock()
	now := time.Now()
	for key, t := range v.tickets {
		if !now.Before(t.expires) {
			delete(v.tickets, key)
		}
	}
	if v.active || len(v.tickets) >= 32 {
		writeServerProblem(c, apiProblem(429, "voice_busy", "A voice session is already active or pending capacity is full.", ""))
		return
	}
	ticket := rand.Text()
	v.tickets[ticket] = voiceTicketData{model: raw.Model, messages: append([]data.Message{}, raw.Messages...), expires: now.Add(30 * time.Second)}
	c.JSON(200, gin.H{"ticket": ticket, "expires_in": 30})
}

type voicePacket struct {
	kind  websocket.MessageType
	data  []byte
	turn  uint32
	force bool
}
type voiceListenEvent struct {
	listener uint64
	event    voiceWorkerEvent
	err      error
}
type voiceTurnResult struct {
	id                       uint32
	question, answer, finish string
	err                      error
}
type voiceSession struct {
	server      *chatServer
	conn        *websocket.Conn
	config      voiceTicketData
	ctx         context.Context
	cancel      context.CancelFunc
	outgoing    chan voicePacket
	commands    chan voiceCommand
	events      chan voiceListenEvent
	results     chan voiceTurnResult
	current     atomic.Uint32
	listenID    uint64
	input       chan []byte
	stopListen  context.CancelFunc
	turnCancel  context.CancelFunc
	turnID      uint32
	utterance   int64
	transcribed bool
	pending     *voiceTurnResult
	muted       bool
}

func (s *chatServer) voiceStream(c *gin.Context) {
	scheme := "http"
	if c.Request.TLS != nil {
		scheme = "https"
	}
	if c.GetHeader("Origin") != scheme+"://"+c.Request.Host {
		writeServerProblem(c, apiProblem(403, "invalid_origin", "Voice connections must use the exact page origin.", ""))
		return
	}
	if s.voice == nil {
		writeServerProblem(c, apiProblem(503, "voice_unavailable", "Voice runtime unavailable.", ""))
		return
	}
	v := s.voice
	v.mu.Lock()
	cfg, ok := v.tickets[c.Query("ticket")]
	if ok {
		delete(v.tickets, c.Query("ticket"))
	}
	if !ok || !time.Now().Before(cfg.expires) {
		v.mu.Unlock()
		writeServerProblem(c, apiProblem(401, "invalid_voice_ticket", "Voice ticket expired or already used.", ""))
		return
	}
	if v.active {
		v.mu.Unlock()
		writeServerProblem(c, apiProblem(429, "voice_busy", "Only one voice session can run at a time.", ""))
		return
	}
	v.active = true
	v.mu.Unlock()
	defer func() { v.mu.Lock(); v.active = false; v.mu.Unlock() }()
	conn, err := websocket.Accept(c.Writer, c.Request, &websocket.AcceptOptions{CompressionMode: websocket.CompressionDisabled})
	if err != nil {
		return
	}
	defer conn.CloseNow()
	conn.SetReadLimit(4096)
	ctx, cancel := context.WithTimeout(c.Request.Context(), 30*time.Minute)
	defer cancel()
	unregister := context.AfterFunc(s.ctx, cancel)
	defer unregister()
	session := &voiceSession{server: s, conn: conn, config: cfg, ctx: ctx, cancel: cancel, outgoing: make(chan voicePacket, 32), commands: make(chan voiceCommand, 64), events: make(chan voiceListenEvent, 32), results: make(chan voiceTurnResult, 4)}
	session.run()
}
func (v *voiceSession) packet(p voicePacket) error {
	if p.turn != 0 && !p.force && p.turn != v.current.Load() {
		return context.Canceled
	}
	timer := time.NewTimer(time.Second)
	defer timer.Stop()
	select {
	case v.outgoing <- p:
		return nil
	case <-v.ctx.Done():
		return v.ctx.Err()
	case <-timer.C:
		v.cancel()
		return errors.New("voice client is too slow")
	}
}
func (v *voiceSession) event(e voiceEvent) error {
	b, err := json.Marshal(e)
	if err != nil {
		return err
	}
	return v.packet(voicePacket{kind: websocket.MessageText, data: b, turn: e.TurnID, force: e.Type == "interrupted" || e.Type == "turn_done" || e.Type == "error"})
}
func (v *voiceSession) writer() {
	for {
		select {
		case <-v.ctx.Done():
			return
		case p := <-v.outgoing:
			if p.turn != 0 && !p.force && p.turn != v.current.Load() {
				continue
			}
			ctx, cancel := context.WithTimeout(v.ctx, v.server.writeTimeout)
			err := v.conn.Write(ctx, p.kind, p.data)
			cancel()
			if err != nil {
				v.cancel()
				return
			}
		}
	}
}
func (v *voiceSession) reader() {
	defer v.cancel()
	for {
		typ, b, err := v.conn.Read(v.ctx)
		if err != nil {
			return
		}
		cmd := voiceCommand{}
		if typ == websocket.MessageBinary {
			if len(b) == 0 || len(b)%2 != 0 || len(b) > 4096 {
				_ = v.conn.Close(websocket.StatusPolicyViolation, "invalid microphone PCM")
				return
			}
			cmd.audio = b
		} else {
			d := json.NewDecoder(strings.NewReader(string(b)))
			d.DisallowUnknownFields()
			if err := d.Decode(&cmd); err != nil || !(cmd.Type == "interrupt" || cmd.Type == "mute" || cmd.Type == "played") {
				_ = v.conn.Close(websocket.StatusPolicyViolation, "invalid voice command")
				return
			}
			if err := d.Decode(new(any)); err != io.EOF {
				_ = v.conn.Close(websocket.StatusPolicyViolation, "invalid voice command")
				return
			}
		}
		select {
		case v.commands <- cmd:
		case <-v.ctx.Done():
			return
		default:
			_ = v.conn.Close(websocket.StatusPolicyViolation, "microphone backlog exceeded")
			return
		}
	}
}
func (v *voiceSession) startListener() {
	v.listenID++
	id := v.listenID
	ctx, cancel := context.WithCancel(v.ctx)
	v.stopListen = cancel
	r, w := io.Pipe()
	// 192 normal 20ms packets cover the bounded 3s worker handoff plus jitter.
	v.input = make(chan []byte, 192)
	input := v.input
	go func() {
		defer w.Close()
		for {
			select {
			case <-ctx.Done():
				return
			case b := <-input:
				if _, err := w.Write(b); err != nil {
					return
				}
			}
		}
	}()
	go func() {
		defer r.Close()
		err := v.server.voice.backend.Listen(ctx, r, func(e voiceWorkerEvent) error {
			select {
			case v.events <- voiceListenEvent{listener: id, event: e}:
				return nil
			case <-ctx.Done():
				return ctx.Err()
			}
		})
		if ctx.Err() == nil {
			select {
			case v.events <- voiceListenEvent{listener: id, err: fmt.Errorf("voice listener ended: %w", err)}:
			case <-ctx.Done():
			}
		}
	}()
	context.AfterFunc(ctx, func() { _ = r.CloseWithError(ctx.Err()); _ = w.CloseWithError(ctx.Err()) })
}
func (v *voiceSession) interrupt() {
	if v.turnCancel != nil {
		v.turnCancel()
		v.turnCancel = nil
	}
	if v.turnID != 0 && v.current.Load() != 0 {
		_ = v.event(voiceEvent{Type: "interrupted", TurnID: v.turnID})
	}
	v.pending = nil
	v.current.Store(0)
}
func (v *voiceSession) run() {
	go v.writer()
	go v.reader()
	v.startListener()
	defer func() {
		v.interrupt()
		if v.stopListen != nil {
			v.stopListen()
		}
	}()
	_ = v.event(voiceEvent{Type: "ready", SessionID: rand.Text(), SampleRate: 16000})
	for {
		select {
		case <-v.ctx.Done():
			return
		case cmd := <-v.commands:
			if cmd.audio != nil {
				if !v.muted {
					select {
					case v.input <- cmd.audio:
					default:
						_ = v.event(voiceEvent{Type: "error", Message: "Microphone processing backlog exceeded."})
						return
					}
				}
				continue
			}
			switch cmd.Type {
			case "interrupt":
				v.interrupt()
			case "mute":
				if cmd.Muted != v.muted {
					v.muted = cmd.Muted
					v.interrupt()
					v.stopListen()
					v.listenID++
					if !v.muted {
						v.startListener()
					}
				}
			case "played":
				if v.pending != nil && v.pending.id == cmd.TurnID && v.current.Load() == cmd.TurnID {
					r := v.pending
					v.config.messages = append(v.config.messages, data.Message{Role: "user", Content: r.question}, data.Message{Role: "assistant", Content: r.answer})
					v.pending = nil
					_ = v.event(voiceEvent{Type: "turn_done", TurnID: r.id})
					v.current.Store(0)
					if v.turnCancel != nil {
						v.turnCancel()
						v.turnCancel = nil
					}
				}
			}
		case got := <-v.events:
			if got.listener != v.listenID || v.muted {
				continue
			}
			if got.err != nil {
				_ = v.event(voiceEvent{Type: "error", Message: "CPU voice listener disconnected."})
				return
			}
			e := got.event
			switch e.Type {
			case "speech_start":
				v.interrupt()
				v.turnID++
				v.current.Store(v.turnID)
				v.utterance = e.Utterance
				v.transcribed = false
				_ = v.event(voiceEvent{Type: "speech_start", TurnID: v.turnID})
			case "transcript":
				if e.Utterance != v.utterance || v.current.Load() != v.turnID || v.transcribed {
					continue
				}
				v.transcribed = true
				text := strings.TrimSpace(e.Text)
				if text == "" {
					v.interrupt()
					continue
				}
				if len(v.config.messages) > 126 {
					_ = v.event(voiceEvent{Type: "error", TurnID: v.turnID, Message: "对话历史已满，请退出并新建会话。"})
					v.interrupt()
					continue
				}
				_ = v.event(voiceEvent{Type: "transcript", TurnID: v.turnID, Text: text})
				_ = v.event(voiceEvent{Type: "thinking", TurnID: v.turnID})
				ctx, cancel := context.WithTimeout(v.ctx, v.server.requestTimeout)
				v.turnCancel = cancel
				id := v.turnID
				history := append([]data.Message{}, v.config.messages...)
				go func() {
					r := v.generate(ctx, id, text, history)
					select {
					case v.results <- r:
					case <-v.ctx.Done():
					}
				}()
			case "error":
				if e.Utterance == 0 || e.Utterance == v.utterance {
					_ = v.event(voiceEvent{Type: "error", TurnID: v.current.Load(), Message: e.Message})
					v.interrupt()
				}
			}
		case r := <-v.results:
			if r.id != v.current.Load() {
				continue
			}
			if r.err != nil {
				_ = v.event(voiceEvent{Type: "error", TurnID: r.id, Message: r.err.Error()})
				v.interrupt()
				continue
			}
			v.pending = &r
			_ = v.event(voiceEvent{Type: "audio_done", TurnID: r.id})
		}
	}
}

func voiceAudioFrame(turn, sequence uint32, rate int, pcm []byte) []byte {
	b := make([]byte, 16+len(pcm))
	copy(b, "TGVA")
	binary.LittleEndian.PutUint32(b[4:], turn)
	binary.LittleEndian.PutUint32(b[8:], sequence)
	binary.LittleEndian.PutUint32(b[12:], uint32(rate))
	copy(b[16:], pcm)
	return b
}
