package main

import (
	"archive/tar"
	"archive/zip"
	"bufio"
	"bytes"
	"compress/gzip"
	"crypto/rand"
	"crypto/sha256"
	"errors"
	"fmt"
	"io"
	"os"
	"path"
	"slices"
	"strconv"
	"strings"
)

type archiveLimits struct {
	perFile int64
	total   int64
	entries int
}

var productionLimits = archiveLimits{64 << 20, 256 << 20, 4096}

type babiMember struct {
	Task       string   `json:"task"`
	Split      string   `json:"split"`
	SourcePath string   `json:"archive_path"`
	Path       string   `json:"path"`
	Bytes      int64    `json:"bytes"`
	SHA256     string   `json:"sha256"`
	Stories    int      `json:"stories"`
	Questions  int      `json:"questions"`
	Sample     []string `json:"first_train_story_excerpt,omitempty"`
}

type zipMember struct {
	Path            string `json:"archive_path"`
	Bytes           int64  `json:"bytes"`
	CompressedBytes uint64 `json:"compressed_bytes"`
	CRC32           string `json:"crc32"`
}

func babiSelection() []babiMember {
	tasks := []string{
		"qa1_single-supporting-fact", "qa2_two-supporting-facts", "qa3_three-supporting-facts",
		"qa9_simple-negation", "qa10_indefinite-knowledge", "qa18_size-reasoning",
	}
	var members []babiMember
	for _, task := range tasks {
		for _, split := range []string{"train", "test"} {
			name := task + "_" + split + ".txt"
			folder := split
			if split == "test" {
				folder = "official-test"
			}
			members = append(members, babiMember{
				Task: task, Split: folder,
				SourcePath: path.Join("tasks_1-20_v1-2/en-10k", name),
				Path:       path.Join("babi/extracted", folder, name),
			})
		}
	}
	return members
}

func extractBabi(root *os.Root, archive string, limits archiveLimits) ([]babiMember, error) {
	file, err := root.Open(archive)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	zr, err := gzip.NewReader(file)
	if err != nil {
		return nil, err
	}
	defer zr.Close()
	limited := &io.LimitedReader{R: zr, N: limits.total + 1}
	tr := tar.NewReader(limited)
	members := babiSelection()
	selected := make(map[string]int, len(members))
	for i, m := range members {
		selected[m.SourcePath] = i
	}
	stage := ".babi-extract-" + rand.Text()
	if err := root.Mkdir(stage, 0o700); err != nil {
		return nil, err
	}
	defer root.RemoveAll(stage)
	seenPaths := make(map[string]bool)
	var totalSize int64
	for {
		header, err := tr.Next()
		if limited.N == 0 {
			return nil, fmt.Errorf("uncompressed stream exceeds %d bytes", limits.total)
		}
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			return nil, err
		}
		if err := recordArchivePath(header.Name, header.Typeflag == tar.TypeDir, seenPaths, limits.entries); err != nil {
			return nil, err
		}
		if header.Typeflag != tar.TypeReg && header.Typeflag != tar.TypeDir {
			return nil, fmt.Errorf("%s: unsupported tar type %q", header.Name, header.Typeflag)
		}
		if header.Size < 0 || header.Size > limits.perFile || header.Size > limits.total-totalSize {
			return nil, fmt.Errorf("%s exceeds uncompressed size limit", header.Name)
		}
		totalSize += header.Size
		if i, ok := selected[header.Name]; ok {
			if header.Typeflag != tar.TypeReg {
				return nil, fmt.Errorf("%s must be a regular file", header.Name)
			}
			data, err := io.ReadAll(tr)
			if limited.N == 0 {
				return nil, fmt.Errorf("uncompressed stream exceeds %d bytes", limits.total)
			}
			if err == nil {
				err = inspectBabiText(data, &members[i])
			}
			if err != nil {
				return nil, fmt.Errorf("inspect %s: %w", header.Name, err)
			}
			if err := root.WriteFile(path.Join(stage, path.Base(header.Name)), data, 0o644); err != nil {
				return nil, err
			}
		}
	}
	// Drain tar padding through gzip so its trailing integrity check also runs.
	if _, err := io.Copy(io.Discard, limited); err != nil {
		return nil, err
	}
	if limited.N == 0 {
		return nil, fmt.Errorf("uncompressed stream exceeds %d bytes", limits.total)
	}
	for _, m := range members {
		if m.Questions == 0 {
			return nil, fmt.Errorf("missing bAbI member %s", m.SourcePath)
		}
	}
	for _, m := range members {
		if _, err := verifyDownload(root, m.Path, download{Size: m.Bytes, SHA256: m.SHA256}); err == nil {
			continue
		}
		if err := root.MkdirAll(path.Dir(m.Path), 0o755); err != nil {
			return nil, err
		}
		if err := root.Rename(path.Join(stage, path.Base(m.SourcePath)), m.Path); err != nil {
			return nil, err
		}
	}
	return members, nil
}

func inspectBabiText(data []byte, member *babiMember) error {
	s := bufio.NewScanner(bytes.NewReader(data))
	previous := 0
	for s.Scan() {
		line := s.Text()
		id, content, ok := strings.Cut(line, " ")
		n, err := strconv.Atoi(id)
		if !ok || err != nil || (n != 1 && (member.Stories == 0 || n != previous+1)) || content == "" {
			return fmt.Errorf("invalid numbered story line")
		}
		if n == 1 {
			member.Stories++
		}
		previous = n
		if strings.Contains(content, "\t") {
			fields := strings.Split(content, "\t")
			if len(fields) != 3 || fields[0] == "" || fields[1] == "" || fields[2] == "" {
				return fmt.Errorf("invalid question, answer or support fields")
			}
			member.Questions++
		}
		if member.Split == "train" && member.Stories == 1 && len(member.Sample) < 16 {
			runes := []rune(line)
			member.Sample = append(member.Sample, string(runes[:min(len(runes), 320)]))
		}
	}
	if err := s.Err(); err != nil {
		return err
	}
	if member.Stories == 0 || member.Questions == 0 {
		return fmt.Errorf("empty story or question inventory")
	}
	member.Bytes = int64(len(data))
	member.SHA256 = fmt.Sprintf("%x", sha256.Sum256(data))
	return nil
}

func inventoryZip(root *os.Root, archive string, limits archiveLimits) ([]zipMember, error) {
	file, err := root.Open(archive)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil {
		return nil, err
	}
	zr, err := zip.NewReader(file, info.Size())
	if err != nil {
		return nil, err
	}
	var members []zipMember
	var total uint64
	seenPaths := make(map[string]bool)
	for _, entry := range zr.File {
		if err := recordArchivePath(entry.Name, entry.FileInfo().IsDir(), seenPaths, limits.entries); err != nil {
			return nil, err
		}
		if !entry.Mode().IsRegular() && !entry.FileInfo().IsDir() {
			return nil, fmt.Errorf("%s: unsupported zip type %s", entry.Name, entry.Mode())
		}
		size := entry.UncompressedSize64
		if size > uint64(limits.perFile) || size > uint64(limits.total)-total {
			return nil, fmt.Errorf("%s exceeds uncompressed size limit", entry.Name)
		}
		if err := verifyZipMember(entry); err != nil {
			return nil, fmt.Errorf("%s: %w", entry.Name, err)
		}
		total += size
		members = append(members, zipMember{entry.Name, int64(size), entry.CompressedSize64, fmt.Sprintf("%08x", entry.CRC32)})
	}
	if len(members) == 0 {
		return nil, fmt.Errorf("empty zip archive")
	}
	slices.SortFunc(members, func(a, b zipMember) int { return strings.Compare(a.Path, b.Path) })
	return members, nil
}

func verifyZipMember(entry *zip.File) error {
	r, err := entry.Open()
	if err != nil {
		return err
	}
	size := int64(entry.UncompressedSize64)
	n, err := io.Copy(io.Discard, io.LimitReader(r, size+1))
	if err := errors.Join(err, r.Close()); err != nil {
		return err
	}
	if n != size {
		return fmt.Errorf("actual uncompressed size %d, expected %d", n, size)
	}
	return nil
}

func recordArchivePath(name string, dir bool, seen map[string]bool, maxEntries int) error {
	if dir {
		name = strings.TrimSuffix(name, "/")
	}
	for _, part := range strings.Split(name, "/") {
		base, _, _ := strings.Cut(part, ".")
		device := strings.ToUpper(strings.TrimSpace(base))
		if part == "" || strings.HasSuffix(part, ".") || strings.HasSuffix(part, " ") || strings.ContainsAny(part, `\:<>"|?*`) || reservedWindowsName(device) || strings.ContainsFunc(part, func(r rune) bool { return r < 32 }) {
			return fmt.Errorf("unsafe archive path %q", name)
		}
	}
	key := strings.ToLower(name)
	if seen[key] {
		return fmt.Errorf("duplicate archive path %q", name)
	}
	if len(seen) >= maxEntries {
		return fmt.Errorf("archive exceeds %d entries", maxEntries)
	}
	seen[key] = true
	return nil
}

func reservedWindowsName(name string) bool {
	switch name {
	case "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$":
		return true
	}
	prefix, tail := "", ""
	if len(name) > 3 {
		prefix, tail = name[:3], name[3:]
	}
	return (prefix == "COM" || prefix == "LPT") && strings.Contains("123456789¹²³", tail) && len([]rune(tail)) == 1
}
