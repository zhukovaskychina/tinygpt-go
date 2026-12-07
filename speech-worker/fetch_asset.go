//go:build ignore

// fetch_asset.go is run by prepare-voice.ps1 when a full asset download stalls.
package main

import (
	"context"
	"crypto/sha256"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

const (
	chunkBytes       = 512 * 1024
	parallelRequests = 48
)

func main() {
	if len(os.Args) != 5 {
		log.Fatal("usage: go run fetch_asset.go <url> <new-file> <size> <sha256>")
	}
	size, err := strconv.ParseInt(os.Args[3], 10, 64)
	if err != nil || size <= 0 {
		log.Fatal("invalid pinned asset size")
	}
	if err := fetch(os.Args[1], os.Args[2], size, os.Args[4]); err != nil {
		log.Fatal(err)
	}
}

func fetch(url, target string, size int64, expectedSHA string) error {
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Minute)
	defer cancel()

	file, err := os.OpenFile(target, os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	keep := false
	defer func() {
		_ = file.Close()
		if !keep {
			_ = os.Remove(target)
		}
	}()

	transport := &http.Transport{
		Proxy: http.ProxyFromEnvironment,
		DialContext: func(ctx context.Context, _, addr string) (net.Conn, error) {
			return (&net.Dialer{Timeout: 12 * time.Second}).DialContext(ctx, "tcp4", addr)
		},
		MaxIdleConns:        parallelRequests,
		MaxIdleConnsPerHost: parallelRequests,
		TLSHandshakeTimeout: 10 * time.Second,
	}
	defer transport.CloseIdleConnections()
	client := &http.Client{Timeout: 70 * time.Second, Transport: transport}
	var done atomic.Int64
	parts := (size + chunkBytes - 1) / chunkBytes
	getPart := func(start int64) error {
		end := min(size-1, start+chunkBytes-1)
		req, err := http.NewRequestWithContext(ctx, "GET", url, nil)
		if err != nil {
			return err
		}
		req.Header.Set("Range", fmt.Sprintf("bytes=%d-%d", start, end))
		response, err := client.Do(req)
		if err != nil {
			return err
		}
		defer response.Body.Close()
		expectedRange := fmt.Sprintf("bytes %d-%d/%d", start, end, size)
		if got := response.Header.Get("Content-Range"); response.StatusCode != http.StatusPartialContent || got != expectedRange {
			return fmt.Errorf("expected HTTP 206 and Content-Range %q, received HTTP %d and %q", expectedRange, response.StatusCode, got)
		}
		part, err := io.ReadAll(io.LimitReader(response.Body, chunkBytes+1))
		if err != nil {
			return err
		}
		if int64(len(part)) != end-start+1 {
			return fmt.Errorf("unexpected range length %d", len(part))
		}
		_, err = file.WriteAt(part, start)
		return err
	}
	offsets := make(chan int64)
	failures := make(chan error, 1)
	var wg sync.WaitGroup
	for i := int64(0); i < min(parallelRequests, parts); i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for offset := range offsets {
				var err error
				for attempt := 0; attempt < 4 && ctx.Err() == nil; attempt++ {
					err = getPart(offset)
					if err == nil {
						break
					}
				}
				if ctx.Err() != nil {
					return
				}
				if err != nil {
					select {
					case failures <- fmt.Errorf("asset range at byte %d: %w", offset, err):
						cancel()
					default:
					}
					return
				}
				if n := done.Add(1); n%25 == 0 || n == parts {
					log.Printf("asset ranges %d/%d", n, parts)
				}
			}
		}()
	}
send:
	for offset := int64(0); offset < size; offset += chunkBytes {
		select {
		case offsets <- offset:
		case <-ctx.Done():
			break send
		}
	}
	close(offsets)
	wg.Wait()
	select {
	case err := <-failures:
		return err
	default:
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	h := sha256.New()
	n, err := io.Copy(h, file)
	if err != nil {
		return err
	}
	if actual := fmt.Sprintf("%x", h.Sum(nil)); n != size || actual != expectedSHA {
		return fmt.Errorf("range download integrity mismatch, size %d/%d, SHA256 %s/%s", n, size, actual, expectedSHA)
	}
	if err := file.Close(); err != nil {
		return err
	}
	keep = true
	return nil
}
