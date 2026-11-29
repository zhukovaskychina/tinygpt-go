package server

import (
	"errors"
	"io"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
)

type serverResponseWriter struct {
	writer       gin.ResponseWriter
	controller   *http.ResponseController
	writeTimeout time.Duration
}

func newServerResponseWriter(w gin.ResponseWriter, timeout time.Duration) serverResponseWriter {
	writer := http.ResponseWriter(w)
	// Gin's Flush has no error return. Keep its accounting for body writes
	// and use the underlying writer for error-aware flushes.
	if wrapper, ok := writer.(interface{ Unwrap() http.ResponseWriter }); ok {
		writer = wrapper.Unwrap()
	}
	return serverResponseWriter{w, http.NewResponseController(writer), timeout}
}

func (w serverResponseWriter) write(data string) error {
	deadlineErr := w.controller.SetWriteDeadline(time.Now().Add(w.writeTimeout))
	// The net/http server writer supports deadlines. In-memory recorders can
	// still exercise the response contract without an actual network write.
	if deadlineErr != nil && !errors.Is(deadlineErr, http.ErrNotSupported) {
		return deadlineErr
	}
	n, err := w.writer.WriteString(data)
	if err != nil {
		return err
	}
	if n != len(data) {
		return io.ErrShortWrite
	}
	if err := w.controller.Flush(); err != nil {
		return err
	}
	if deadlineErr == nil {
		// Keep this connection available for subsequent writes after successful
		// transport progress. Generation time has a separate context deadline.
		return w.controller.SetWriteDeadline(time.Time{})
	}
	return nil
}
