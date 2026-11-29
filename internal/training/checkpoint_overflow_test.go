package training

import (
	"os"
	"path/filepath"
	"testing"
)

func TestCheckpointRejectsOverflowingConfig(t *testing.T) {
	file := filepath.Join(t.TempDir(), "overflow.json")
	data := `{"version":1,"config":{"vocab_size":3,"context":4,"dim":4611686018427387904,"heads":1,"layers":1},"vocabulary":"a","weights":[]}`
	if err := os.WriteFile(file, []byte(data), 0600); err != nil {
		t.Fatal(err)
	}
	if _, _, err := LoadCheckpoint(file); err == nil {
		t.Fatal("accepted overflowing configuration")
	}
}
