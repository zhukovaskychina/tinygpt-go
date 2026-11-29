package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

type download struct {
	Path   string `json:"path"`
	URL    string `json:"url"`
	Size   int64  `json:"bytes"`
	SHA256 string `json:"sha256"`
}

type partialOrigin struct {
	URL    string `json:"url"`
	SHA256 string `json:"sha256"`
	ETag   string `json:"etag"`
}

var (
	errHashMismatch = errors.New("SHA256 mismatch")
	errRestart      = errors.New("range response does not match the partial download")
)

func fetchFile(ctx context.Context, client *http.Client, root *os.Root, file download) (time.Time, bool, error) {
	if retrieved, err := verifyDownload(root, file.Path, file); err == nil {
		return retrieved, true, nil
	}
	if err := root.MkdirAll(filepath.Dir(file.Path), 0o755); err != nil {
		return time.Time{}, false, err
	}
	part := file.Path + ".part"
	if retrieved, err := verifyDownload(root, part, file); err == nil {
		return retrieved, false, promoteDownload(root, part, file.Path)
	}
	offset, etag := partialState(root, part, file)
	if err := transfer(ctx, client, root, file, part, offset, etag); err != nil {
		if !errors.Is(err, errRestart) && !(offset > 0 && errors.Is(err, errHashMismatch)) {
			return time.Time{}, false, err
		}
		if err := transfer(ctx, client, root, file, part, 0, ""); err != nil {
			return time.Time{}, false, err
		}
	}
	retrieved, err := verifyDownload(root, part, file)
	if err != nil {
		return time.Time{}, false, err
	}
	return retrieved, false, promoteDownload(root, part, file.Path)
}

func partialState(root *os.Root, part string, file download) (int64, string) {
	info, err := root.Lstat(part)
	if err != nil || !info.Mode().IsRegular() || info.Size() <= 0 || info.Size() >= file.Size {
		return 0, ""
	}
	receipt, err := root.Open(part + ".json")
	if err != nil {
		return 0, ""
	}
	defer receipt.Close()
	var origin partialOrigin
	if err := json.NewDecoder(io.LimitReader(receipt, 8192)).Decode(&origin); err != nil || origin.URL != file.URL || origin.SHA256 != file.SHA256 {
		return 0, ""
	}
	return info.Size(), origin.ETag
}

func transfer(ctx context.Context, client *http.Client, root *os.Root, file download, part string, offset int64, etag string) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, file.URL, nil)
	if err != nil {
		return err
	}
	req.Header.Set("Accept-Encoding", "identity")
	if offset > 0 {
		req.Header.Set("Range", fmt.Sprintf("bytes=%d-", offset))
		if strings.HasPrefix(etag, `"`) && strings.HasSuffix(etag, `"`) {
			req.Header.Set("If-Range", etag)
		}
	}
	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	responseETag := resp.Header.Get("ETag")
	switch resp.StatusCode {
	case http.StatusOK:
		offset = 0 // If-Range failed or the server ignored Range. Use the full response.
	case http.StatusPartialContent:
		wantedRange := fmt.Sprintf("bytes %d-%d/%d", offset, file.Size-1, file.Size)
		if offset == 0 {
			return fmt.Errorf("unexpected partial response to a full request")
		}
		if resp.Header.Get("Content-Range") != wantedRange || (etag != "" && responseETag != etag) {
			return errRestart
		}
	case http.StatusRequestedRangeNotSatisfiable:
		if offset > 0 {
			return errRestart
		}
		return fmt.Errorf("HTTP %s", resp.Status)
	default:
		return fmt.Errorf("HTTP %s", resp.Status)
	}
	if coding := resp.Header.Get("Content-Encoding"); coding != "" && coding != "identity" {
		return fmt.Errorf("unexpected Content-Encoding %q", coding)
	}
	remaining := file.Size - offset
	if resp.ContentLength >= 0 && resp.ContentLength != remaining {
		if offset > 0 {
			return errRestart
		}
		return fmt.Errorf("Content-Length %d, expected %d", resp.ContentLength, remaining)
	}
	if offset == 0 {
		// Remove the old partial before recording the new response identity.
		if err := removeIfExists(root, part); err != nil {
			return err
		}
		if err := writeJSON(root, part+".json", partialOrigin{file.URL, file.SHA256, responseETag}); err != nil {
			return err
		}
	}
	flags := os.O_WRONLY | os.O_APPEND
	if offset == 0 {
		flags = os.O_WRONLY | os.O_CREATE | os.O_EXCL
	}
	out, err := root.OpenFile(part, flags, 0o644)
	if err != nil {
		return err
	}
	written, copyErr := io.Copy(out, io.LimitReader(resp.Body, remaining+1))
	closeErr := out.Close()
	if written > remaining {
		_ = removeIfExists(root, part)
		return fmt.Errorf("response exceeds expected size %d", file.Size)
	}
	if copyErr != nil || closeErr != nil {
		return errors.Join(copyErr, closeErr)
	}
	if written != remaining {
		return fmt.Errorf("incomplete download: read %d of %d response bytes", written, remaining)
	}
	if _, err := verifyDownload(root, part, file); err != nil {
		if errors.Is(err, errHashMismatch) {
			_ = removeIfExists(root, part)
		}
		return err
	}
	return nil
}

func verifyDownload(root *os.Root, name string, file download) (time.Time, error) {
	info, err := root.Lstat(name)
	if err != nil {
		return time.Time{}, err
	}
	if !info.Mode().IsRegular() || info.Size() != file.Size {
		return time.Time{}, fmt.Errorf("%s does not match expected file type and size", name)
	}
	in, err := root.Open(name)
	if err != nil {
		return time.Time{}, err
	}
	defer in.Close()
	hash := sha256.New()
	size, err := io.Copy(hash, io.LimitReader(in, file.Size+1))
	if err != nil {
		return time.Time{}, err
	}
	if size != file.Size || fmt.Sprintf("%x", hash.Sum(nil)) != file.SHA256 {
		return time.Time{}, errHashMismatch
	}
	return info.ModTime().UTC(), nil
}

func promoteDownload(root *os.Root, partial, complete string) error {
	if err := root.Rename(partial, complete); err != nil {
		return err
	}
	return removeIfExists(root, partial+".json")
}

func removeIfExists(root *os.Root, name string) error {
	err := root.Remove(name)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	return err
}

func writeJSON(root *os.Root, name string, value any) error {
	data, err := json.MarshalIndent(value, "", "  ")
	if err != nil {
		return err
	}
	return writeAtomic(root, name, append(data, '\n'))
}

func writeAtomic(root *os.Root, name string, data []byte) error {
	tmp := name + ".tmp-" + rand.Text()
	out, err := root.OpenFile(tmp, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer removeIfExists(root, tmp)
	_, err = out.Write(data)
	if err := errors.Join(err, out.Close()); err != nil {
		return err
	}
	return root.Rename(tmp, name)
}
