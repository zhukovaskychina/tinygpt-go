package cli

import (
	"bytes"
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

// Optional real-binary migration check. Uses tiny four-dimensional fixtures,
// never a production corpus, checkpoint or running model process.
func TestDecisionLegacyBinaryDefaultParity(t *testing.T) {
	if os.Getenv("TINYGPT_COMPARE_LEGACY_BINARY") == "" {
		t.Skip("set TINYGPT_COMPARE_LEGACY_BINARY=1")
	}
	binary, err := filepath.Abs("out/tinygpt-exp.exe")
	if err != nil {
		t.Fatal(err)
	}
	f := newContinuationFixture(t)
	oldRun := func(out string, steps int) {
		t.Helper()
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		defer cancel()
		cmd := exec.CommandContext(ctx, binary, append([]string{"train-chat"}, f.args(out, steps, "-save-state")...)...)
		if output, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("old binary: %v %s", err, output)
		}
	}
	old4, old2, new4, resumed := f.path("old4.json"), f.path("old2.json"), f.path("new4.json"), f.path("resumed.json")
	oldRun(old4, 4)
	oldRun(old2, 2)
	runContinuation(t, f.args(new4, 4, "-save-state"))
	runContinuation(t, f.args(resumed, 2, "-init", old2, "-resume-state", old2+".adam.json", "-save-state"))
	for _, path := range []string{new4, resumed} {
		if !bytes.Equal(readContinuationFile(t, old4), readContinuationFile(t, path)) {
			t.Fatal("share0 changed old model trajectory")
		}
	}
	if !bytes.Equal(readContinuationFile(t, new4+".adam.json"), readContinuationFile(t, resumed+".adam.json")) {
		t.Fatal("v1 to v2 continuation state differs from uninterrupted v2")
	}
	t.Log("actual v1 binary/default v2 weights and v1-to-v2 resumed optim.Adam trajectory match")
}
