package main

import (
	"context"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"testing"
)

func TestFetchResumesAndVerifiesCompleteFile(t *testing.T) {
	const data = "0123456789abcdef"
	var requestCount int
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requestCount++
		w.Header().Set("ETag", `"version1"`)
		switch requestCount {
		case 1:
			w.Header().Set("Content-Length", "16")
			fmt.Fprint(w, data[:6])
		case 2:
			if r.Header.Get("Range") != "bytes=6-" || r.Header.Get("If-Range") != `"version1"` {
				t.Errorf("unexpected resume headers: %v", r.Header)
			}
			w.Header().Set("Content-Range", "bytes 6-15/16")
			w.WriteHeader(http.StatusPartialContent)
			fmt.Fprint(w, data[6:])
		default:
			t.Error("complete verified file triggered an HTTP request")
		}
	}))
	defer server.Close()
	root, file := testDownload(t, data, server.URL)
	if _, reused, err := fetchFile(context.Background(), server.Client(), root, file); err == nil || reused {
		t.Fatalf("truncated response: reused=%v err=%v", reused, err)
	}
	if _, reused, err := fetchFile(context.Background(), server.Client(), root, file); err != nil || reused {
		t.Fatalf("resume: reused=%v err=%v", reused, err)
	}
	assertFile(t, root, file.Path, data)
	if _, reused, err := fetchFile(context.Background(), server.Client(), root, file); err != nil || !reused {
		t.Fatalf("verify complete file: reused=%v err=%v", reused, err)
	}
}

func TestFetchRestartsUnsafeResume(t *testing.T) {
	const data = "0123456789abcdef"
	for _, scenario := range []string{"ignored-range", "changed-entity", "wrong-range", "corrupt-part", "unsatisfiable"} {
		t.Run(scenario, func(t *testing.T) {
			var requests int
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				requests++
				if requests == 1 && r.Header.Get("Range") != "bytes=6-" {
					t.Errorf("first request should attempt resume: %v", r.Header)
				}
				if requests > 1 && r.Header.Get("Range") != "" {
					t.Errorf("restart should be unconditional: %v", r.Header)
				}
				if requests == 2 || scenario == "ignored-range" {
					w.Header().Set("ETag", `"v2"`)
					fmt.Fprint(w, data)
					return
				}
				if scenario == "unsatisfiable" {
					w.WriteHeader(http.StatusRequestedRangeNotSatisfiable)
					return
				}
				w.Header().Set("ETag", `"v1"`)
				w.Header().Set("Content-Range", "bytes 6-15/16")
				if scenario == "changed-entity" {
					w.Header().Set("ETag", `"v2"`)
				}
				if scenario == "wrong-range" {
					w.Header().Set("Content-Range", "bytes 2-11/16")
				}
				w.WriteHeader(http.StatusPartialContent)
				fmt.Fprint(w, data[6:])
			}))
			defer server.Close()
			root, file := testDownload(t, data, server.URL)
			prefix := data[:6]
			if scenario == "corrupt-part" {
				prefix = "xxxxxx"
			}
			if err := root.WriteFile(file.Path+".part", []byte(prefix), 0o600); err != nil {
				t.Fatal(err)
			}
			if err := writeJSON(root, file.Path+".part.json", partialOrigin{file.URL, file.SHA256, `"v1"`}); err != nil {
				t.Fatal(err)
			}
			if _, _, err := fetchFile(context.Background(), server.Client(), root, file); err != nil {
				t.Fatal(err)
			}
			assertFile(t, root, file.Path, data)
			wantRequests := 2
			if scenario == "ignored-range" {
				wantRequests = 1
			}
			if requests != wantRequests {
				t.Fatalf("HTTP requests = %d, want %d", requests, wantRequests)
			}
		})
	}
}

func TestFetchRepairsExistingAndRejectsInvalidReplacement(t *testing.T) {
	const data = "0123456789abcdef"
	const corrupt = "xxxxxxxxxxxxxxxx"
	for _, invalid := range []string{"wrong-hash", "too-long", "status-rejected", "repair"} {
		t.Run(invalid, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				switch invalid {
				case "wrong-hash":
					fmt.Fprint(w, corrupt)
				case "too-long":
					w.WriteHeader(http.StatusOK)
					w.(http.Flusher).Flush()
					fmt.Fprint(w, data+"extra")
				case "status-rejected":
					w.WriteHeader(http.StatusBadGateway)
					fmt.Fprint(w, data)
				case "repair":
					fmt.Fprint(w, data)
				}
			}))
			defer server.Close()
			root, file := testDownload(t, data, server.URL)
			if err := root.WriteFile(file.Path, []byte(corrupt), 0o600); err != nil {
				t.Fatal(err)
			}
			_, reused, err := fetchFile(context.Background(), server.Client(), root, file)
			if reused || (err == nil) != (invalid == "repair") {
				t.Fatalf("unexpected fetch result: reused=%v err=%v", reused, err)
			}
			if invalid == "repair" {
				assertFile(t, root, file.Path, data)
			} else {
				assertFile(t, root, file.Path, corrupt)
			}
		})
	}
}

func testDownload(t *testing.T, data, url string) (*os.Root, download) {
	t.Helper()
	root, err := os.OpenRoot(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = root.Close() })
	return root, download{Path: "data", URL: url, Size: int64(len(data)), SHA256: fmt.Sprintf("%x", sha256.Sum256([]byte(data)))}
}

func assertFile(t *testing.T, root *os.Root, name, want string) {
	t.Helper()
	got, err := root.ReadFile(name)
	if err != nil || string(got) != want {
		t.Fatalf("read %q: got %q, want %q, err=%v", name, got, want, err)
	}
}
