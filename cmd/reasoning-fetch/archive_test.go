package main

import (
	"archive/tar"
	"archive/zip"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"fmt"
	"os"
	"strings"
	"testing"
)

func TestBabiExtractsOnlySelectedSplits(t *testing.T) {
	const contents = "1 John went to the hall.\n2 Where is John?\thall\t1\n1 Mary went to the park.\n2 Where is Mary?\tpark\t1\n"
	files := []fixtureMember{{"tasks_1-20_v1-2/fr-10k/qa1_train.txt", contents, tar.TypeReg}}
	for _, member := range babiSelection() {
		files = append(files, fixtureMember{member.SourcePath, contents, tar.TypeReg})
	}
	root, _ := testDownload(t, "", "")
	if err := root.WriteFile("source.tar.gz", fixturesTar(t, files), 0o600); err != nil {
		t.Fatal(err)
	}
	got, err := extractBabi(root, "source.tar.gz", productionLimits)
	if err != nil || len(got) != 12 {
		t.Fatalf("inventory count %d, err=%v", len(got), err)
	}
	for _, file := range got {
		assertFile(t, root, file.Path, contents)
		if file.Bytes != int64(len(contents)) || file.SHA256 != fmt.Sprintf("%x", sha256.Sum256([]byte(contents))) || file.Stories != 2 || file.Questions != 2 {
			t.Fatalf("unexpected metadata: %+v", file)
		}
		if (len(file.Sample) > 0) != (file.Split == "train") {
			t.Fatalf("unexpected sample metadata: %+v", file)
		}
	}
	if _, err := root.Stat("babi/fr-10k/qa1_train.txt"); !os.IsNotExist(err) {
		t.Fatalf("unexpected unselected file: %v", err)
	}
}

func TestBabiRejectsUnsafeOrOversizeArchive(t *testing.T) {
	for _, tt := range []struct {
		name  string
		files []fixtureMember
		limit archiveLimits
		want  string
	}{
		{"traversal", []fixtureMember{{"../escape.txt", "a", tar.TypeReg}}, productionLimits, "unsafe archive path"},
		{"windows-separator", []fixtureMember{{`a\escape.txt`, "a", tar.TypeReg}}, productionLimits, "unsafe archive path"},
		{"windows-device", []fixtureMember{{"AUX.txt", "", tar.TypeReg}}, productionLimits, "unsafe archive path"},
		{"symlink", []fixtureMember{{"symlink", "", tar.TypeSymlink}}, productionLimits, "unsupported tar type"},
		{"hardlink", []fixtureMember{{"hardlink", "", tar.TypeLink}}, productionLimits, "unsupported tar type"},
		{"duplicates", []fixtureMember{{"safe", "", tar.TypeReg}, {"safe", "", tar.TypeReg}}, productionLimits, "duplicate archive path"},
		{"single-file-limit", []fixtureMember{{"large", "abc", tar.TypeReg}}, archiveLimits{2, 8192, 8}, "uncompressed size limit"},
		{"stream-limit", []fixtureMember{{"one", "abc", tar.TypeReg}, {"two", "abc", tar.TypeReg}}, archiveLimits{10, 1024, 8}, "uncompressed stream exceeds"},
	} {
		t.Run(tt.name, func(t *testing.T) {
			root, _ := testDownload(t, "", "")
			if err := root.WriteFile("source.tar.gz", fixturesTar(t, tt.files), 0o600); err != nil {
				t.Fatal(err)
			}
			if _, err := extractBabi(root, "source.tar.gz", tt.limit); err == nil || !strings.Contains(err.Error(), tt.want) {
				t.Fatalf("want %q, got %v", tt.want, err)
			}
		})
	}
}

func TestZipInventoryChecksPathModeSizeAndCRC(t *testing.T) {
	for _, tt := range []struct {
		name string
		path string
		mode os.FileMode
		crc  bool
		cap  int64
		want string
	}{
		{"valid", "data.json", 0o600, true, 32, ""},
		{"path", "../data.json", 0o600, true, 32, "unsafe archive path"},
		{"mode", "data.json", os.ModeSymlink | 0o600, true, 32, "unsupported zip type"},
		{"size", "data.json", 0o600, true, 1, "uncompressed size limit"},
		{"crc", "data.json", 0o600, false, 32, "checksum"},
	} {
		t.Run(tt.name, func(t *testing.T) {
			var payload bytes.Buffer
			zw := zip.NewWriter(&payload)
			header := &zip.FileHeader{Name: tt.path, Method: zip.Store}
			header.SetMode(tt.mode)
			w, err := zw.CreateHeader(header)
			if err != nil {
				t.Fatal(err)
			}
			if _, err := w.Write([]byte(`{"unique":"body"}`)); err != nil {
				t.Fatal(err)
			}
			if err := zw.Close(); err != nil {
				t.Fatal(err)
			}
			if !tt.crc {
				payload.Bytes()[bytes.Index(payload.Bytes(), []byte("unique"))] = 'U'
			}
			root, _ := testDownload(t, "", "")
			if err := root.WriteFile("source.zip", payload.Bytes(), 0o600); err != nil {
				t.Fatal(err)
			}
			entries, err := inventoryZip(root, "source.zip", archiveLimits{tt.cap, 64, 8})
			if tt.want == "" {
				if err != nil || len(entries) != 1 || entries[0].Bytes != 17 {
					t.Fatalf("entries=%+v err=%v", entries, err)
				}
			} else if err == nil || !strings.Contains(err.Error(), tt.want) {
				t.Fatalf("want %q, got %v", tt.want, err)
			}
		})
	}
}

type fixtureMember struct {
	name string
	data string
	kind byte
}

func fixturesTar(t *testing.T, files []fixtureMember) []byte {
	t.Helper()
	var payload bytes.Buffer
	gz := gzip.NewWriter(&payload)
	tw := tar.NewWriter(gz)
	for _, file := range files {
		header := &tar.Header{Name: file.name, Size: int64(len(file.data)), Mode: 0o600, Typeflag: file.kind, Linkname: "../elsewhere"}
		if err := tw.WriteHeader(header); err != nil {
			t.Fatal(err)
		}
		if _, err := tw.Write([]byte(file.data)); err != nil {
			t.Fatal(err)
		}
	}
	if err := tw.Close(); err != nil {
		t.Fatal(err)
	}
	if err := gz.Close(); err != nil {
		t.Fatal(err)
	}
	return payload.Bytes()
}
