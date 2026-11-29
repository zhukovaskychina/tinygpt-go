package server

import (
	"encoding/json"
	"time"
	"tinygpt/internal/generate"

	"github.com/gin-gonic/gin"
)

type serverSSE struct {
	output       serverResponseWriter
	meta         serverResponseMeta
	includeUsage bool
}

func newServerSSE(c *gin.Context, meta serverResponseMeta, includeUsage bool, writeTimeout time.Duration) *serverSSE {
	c.Header("Content-Type", "text/event-stream; charset=utf-8")
	c.Header("Cache-Control", "no-cache")
	c.Header("X-Accel-Buffering", "no")
	meta.Object = "chat.completion.chunk"
	return &serverSSE{newServerResponseWriter(c.Writer, writeTimeout), meta, includeUsage}
}

func (s *serverSSE) write(data string) error {
	return s.output.write("data: " + data + "\n\n")
}

func (s *serverSSE) json(payload any) error {
	data, err := json.Marshal(payload)
	if err != nil {
		return err
	}
	return s.write(string(data))
}

func (s *serverSSE) choice(delta serverDelta, finish *string) error {
	event := serverStreamEvent{
		serverResponseMeta: s.meta,
		Choices:            []serverStreamChoice{{Index: 0, Delta: delta, FinishReason: finish}},
	}
	if s.includeUsage {
		null := json.RawMessage("null")
		event.Usage = &null
	}
	return s.json(event)
}

func (s *serverSSE) start() error {
	empty := ""
	return s.choice(serverDelta{Role: "assistant", Content: &empty}, nil)
}

func (s *serverSSE) content(delta string) error {
	return s.choice(serverDelta{Content: &delta}, nil)
}

func (s *serverSSE) finish(result generate.GenerationResult) error {
	if err := s.choice(serverDelta{}, &result.FinishReason); err != nil {
		return err
	}
	if s.includeUsage {
		b, err := json.Marshal(usageFromGeneration(result))
		if err != nil {
			return err
		}
		usage := json.RawMessage(b)
		event := serverStreamEvent{s.meta, []serverStreamChoice{}, &usage}
		if err := s.json(event); err != nil {
			return err
		}
	}
	return s.write("[DONE]")
}
