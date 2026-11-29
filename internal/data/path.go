package data

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

// SameFilePath reports whether two paths resolve to the same file on disk.
func SameFilePath(a, b string) bool {
	x, errA := filepath.Abs(a)
	y, errB := filepath.Abs(b)
	if errA == nil && errB == nil && (filepath.Clean(x) == filepath.Clean(y) || runtime.GOOS == "windows" && strings.EqualFold(filepath.Clean(x), filepath.Clean(y))) {
		return true
	}
	i, errA := os.Stat(a)
	j, errB := os.Stat(b)
	return errA == nil && errB == nil && os.SameFile(i, j)
}
