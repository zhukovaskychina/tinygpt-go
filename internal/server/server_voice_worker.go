package server

import (
	"bufio"
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

type voiceWorkerClient struct {
	url, token string
	http       *http.Client
}

func (b *voiceWorkerClient) request(ctx context.Context, method, path string, body io.Reader) (*http.Response, error) {
	req, err := http.NewRequestWithContext(ctx, method, b.url+path, body)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Authorization", "Bearer "+b.token)
	req.Header.Set("Content-Type", "application/octet-stream")
	return b.http.Do(req)
}
func (b *voiceWorkerClient) Listen(ctx context.Context, pcm io.Reader, emit func(voiceWorkerEvent) error) error {
	handoff, cancelHandoff := context.WithTimeout(ctx, 3*time.Second)
	defer cancelHandoff()
	deadline := time.Now().Add(3 * time.Second)
	for {
		// Wait before opening the upload: retrying an HTTP request with a
		// continuous microphone body can consume bytes on a rejected attempt.
		health, err := b.request(handoff, "GET", "/healthz", nil)
		if err != nil {
			return err
		}
		var availability struct {
			Busy bool `json:"listen_busy"`
		}
		err = json.NewDecoder(io.LimitReader(health.Body, 4096)).Decode(&availability)
		health.Body.Close()
		if err != nil || health.StatusCode != 200 {
			return errors.New("CPU voice worker health check failed")
		}
		if !availability.Busy {
			break
		}
		if !time.Now().Before(deadline) {
			return errors.New("CPU voice listener is still busy")
		}
		timer := time.NewTimer(100 * time.Millisecond)
		select {
		case <-handoff.Done():
			timer.Stop()
			return handoff.Err()
		case <-timer.C:
		}
	}
	cancelHandoff()
	res, err := b.request(ctx, "POST", "/listen", pcm)
	if err != nil {
		return err
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return fmt.Errorf("voice listener HTTP %d", res.StatusCode)
	}
	scan := bufio.NewScanner(res.Body)
	scan.Buffer(make([]byte, 4096), 64<<10)
	for scan.Scan() {
		var e voiceWorkerEvent
		if err := json.Unmarshal(scan.Bytes(), &e); err != nil {
			return fmt.Errorf("invalid voice worker event: %w", err)
		}
		if err := emit(e); err != nil {
			return err
		}
	}
	if err := scan.Err(); err != nil {
		return err
	}
	return io.EOF
}
func (b *voiceWorkerClient) Synthesize(ctx context.Context, text string, emit func([]byte, int) error) error {
	payload, _ := json.Marshal(map[string]string{"text": text})
	var res *http.Response
	// A canceled native sentence can still own the worker briefly. Retry only busy,
	// with a deadline, instead of spawning additional native synthesis tasks.
	deadline := time.Now().Add(5 * time.Second)
	for {
		req, err := http.NewRequestWithContext(ctx, "POST", b.url+"/synthesize", bytes.NewReader(payload))
		if err != nil {
			return err
		}
		req.Header.Set("Authorization", "Bearer "+b.token)
		req.Header.Set("Content-Type", "application/json")
		res, err = b.http.Do(req)
		if err != nil {
			return err
		}
		if res.StatusCode != 429 || !time.Now().Before(deadline) {
			break
		}
		res.Body.Close()
		timer := time.NewTimer(100 * time.Millisecond)
		select {
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		case <-timer.C:
		}
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return fmt.Errorf("CPU speech synthesis HTTP %d", res.StatusCode)
	}
	rate, err := strconv.Atoi(res.Header.Get("X-Audio-Sample-Rate"))
	if err != nil || rate < 8000 || rate > 96000 {
		return errors.New("invalid CPU speech sample rate")
	}
	buf := make([]byte, 4801)
	tail := 0
	received := false
	for {
		n, readErr := res.Body.Read(buf[tail:])
		n += tail
		even := n - n%2
		if even > 0 {
			if err := emit(buf[:even], rate); err != nil {
				return err
			}
			received = true
		}
		tail = n - even
		if tail > 0 {
			buf[0] = buf[even]
		}
		if readErr != nil {
			if readErr != io.EOF {
				return readErr
			}
			if tail != 0 {
				return errors.New("truncated PCM sample")
			}
			if !received {
				return errors.New("speech synthesis returned no audio")
			}
			return nil
		}
	}
}

// Own only this child process. No global PATH/environment changes are required.
func startVoiceWorker(ctx context.Context, executable, config string) (*voiceWorkerClient, func(), error) {
	executable, err := filepath.Abs(executable)
	if err != nil {
		return nil, nil, err
	}
	config, err = filepath.Abs(config)
	if err != nil {
		return nil, nil, err
	}
	if _, err := os.Stat(config); err != nil {
		return nil, nil, fmt.Errorf("voice config: %w", err)
	}
	childCtx, stop := context.WithCancel(ctx)
	cmd := exec.CommandContext(childCtx, executable, "-config", config, "-addr", "127.0.0.1:0")
	hideVoiceWindow(cmd)
	token := rand.Text()
	cmd.Env = append(os.Environ(), "TINYGPT_VOICE_WORKER_TOKEN="+token)
	cmd.Stderr = os.Stderr
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		stop()
		return nil, nil, err
	}
	if err := cmd.Start(); err != nil {
		stop()
		return nil, nil, fmt.Errorf("start CPU voice worker: %w", err)
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	cleanup := func() {
		stop()
		select {
		case <-done:
		case <-time.After(3 * time.Second):
			if cmd.Process != nil {
				_ = cmd.Process.Kill()
			}
		}
	}
	ready := make(chan struct {
		line string
		err  error
	}, 1)
	go func() {
		scanner := bufio.NewScanner(stdout)
		scanner.Buffer(make([]byte, 1024), 4096)
		if scanner.Scan() {
			ready <- struct {
				line string
				err  error
			}{scanner.Text(), nil}
			_, _ = io.Copy(io.Discard, stdout)
		} else {
			ready <- struct {
				line string
				err  error
			}{"", scanner.Err()}
		}
	}()
	startup := time.NewTimer(2 * time.Minute)
	defer startup.Stop()
	var line string
	select {
	case r := <-ready:
		if r.err != nil || r.line == "" {
			cleanup()
			return nil, nil, fmt.Errorf("voice worker did not announce readiness: %v", r.err)
		}
		line = r.line
	case <-startup.C:
		cleanup()
		return nil, nil, errors.New("CPU voice worker startup timed out")
	case <-ctx.Done():
		cleanup()
		return nil, nil, ctx.Err()
	}
	var announcement struct {
		URL string `json:"url"`
	}
	if err := json.Unmarshal([]byte(line), &announcement); err != nil {
		cleanup()
		return nil, nil, fmt.Errorf("invalid voice readiness: %w", err)
	}
	u, err := url.Parse(announcement.URL)
	if err != nil || u.Scheme != "http" || u.Hostname() != "127.0.0.1" || u.Port() == "" || u.User != nil || u.RawQuery != "" || strings.Trim(u.Path, "/") != "" {
		cleanup()
		return nil, nil, errors.New("voice worker must listen on a loopback HTTP port")
	}
	backend := &voiceWorkerClient{url: strings.TrimRight(announcement.URL, "/"), token: token, http: &http.Client{}}
	checkCtx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	res, err := backend.request(checkCtx, "GET", "/healthz", nil)
	if err != nil {
		cleanup()
		return nil, nil, err
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		cleanup()
		return nil, nil, fmt.Errorf("voice health HTTP %d", res.StatusCode)
	}
	return backend, cleanup, nil
}
