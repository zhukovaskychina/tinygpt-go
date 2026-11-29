package jsonstrict

import (
	"os"
	"path/filepath"
	"testing"
)

// TestMain runs every test from the module root so fixtures written as
// "data/..." and "out/..." keep resolving after the package move.
func TestMain(m *testing.M) {
	if wd, err := os.Getwd(); err == nil {
		for dir := wd; ; dir = filepath.Dir(dir) {
			if _, err := os.Stat(filepath.Join(dir, "go.mod")); err == nil {
				_ = os.Chdir(dir)
				break
			}
			if filepath.Dir(dir) == dir {
				break
			}
		}
	}
	os.Exit(m.Run())
}
