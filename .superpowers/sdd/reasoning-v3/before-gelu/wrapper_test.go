package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"testing"
)

func TestPowerShellWrapperForwardsOutFlag(t *testing.T) {
	if runtime.GOOS != "windows" {
		t.Skip("Windows PowerShell wrapper")
	}
	checkpoint := filepath.Join(t.TempDir(), "model.json")
	cmd := exec.Command("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "run.ps1", "train", "-steps", "1", "-out", checkpoint)
	output, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("wrapper: %v\n%s", err, output)
	}
	if _, err := os.Stat(checkpoint); err != nil {
		t.Fatalf("wrapper did not forward -out: %v\n%s", err, output)
	}
}
