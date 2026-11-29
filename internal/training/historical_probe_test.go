package training

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const historicalProbeOptInEnv = "TINYGPT_RUN_HISTORICAL_PROBES"

func historicalProbesEnabled() bool {
	return os.Getenv(historicalProbeOptInEnv) == "1"
}

func requireHistoricalProbeOptIn(t *testing.T) {
	t.Helper()
	if !historicalProbesEnabled() {
		t.Skipf("slow historical checkpoint probe; set %s=1 to run separately", historicalProbeOptInEnv)
	}
}

func historicalProbeOutputPath(t *testing.T, runRoot, previousPath string) string {
	t.Helper()
	name := strings.NewReplacer("/", "-", "\\", "-", " ", "-").Replace(t.Name())
	if err := os.MkdirAll(runRoot, 0o755); err != nil {
		t.Fatal(err)
	}
	base := time.Now().UTC().Format("20060102T150405.000000000Z") + "-" + name
	var runDir string
	for attempt := 0; ; attempt++ {
		runID := base
		if attempt > 0 {
			runID = fmt.Sprintf("%s-%d", base, attempt)
		}
		runDir = filepath.Join(runRoot, runID)
		err := os.Mkdir(runDir, 0o755)
		if err == nil {
			break
		}
		if !os.IsExist(err) {
			t.Fatal(err)
		}
	}
	output := filepath.Join(runDir, filepath.Base(previousPath))
	t.Logf("historical probe output: %s", output)
	return output
}

func logHistoricalProbeStart(t *testing.T) {
	t.Helper()
	fmt.Printf("historical probe started: %s\n", t.Name())
}

func TestHistoricalProbeRequiresExplicitOptIn(t *testing.T) {
	t.Setenv(historicalProbeOptInEnv, "")
	if historicalProbesEnabled() {
		t.Fatal("historical probes must be disabled in the default test suite")
	}
	t.Setenv(historicalProbeOptInEnv, "1")
	if !historicalProbesEnabled() {
		t.Fatal("explicit historical-probe opt-in should enable the probe group")
	}
}

func TestHistoricalProbeOutputIsRunScopedAndPreservesFrozenPath(t *testing.T) {
	runRoot := t.TempDir()
	frozenPath := filepath.Join("out", "reasoning-expansion", "v4-probe", "report.json")
	path := historicalProbeOutputPath(t, runRoot, frozenPath)
	path2 := historicalProbeOutputPath(t, runRoot, frozenPath)
	if path == path2 {
		t.Fatalf("repeated probe invocations must receive different output paths: %q", path)
	}
	if path == frozenPath || filepath.Dir(path) == filepath.Dir(frozenPath) {
		t.Fatalf("historical run output %q aliases frozen report %q", path, frozenPath)
	}
	if _, err := os.Stat(path); !os.IsNotExist(err) {
		t.Fatalf("unique output path should not exist before probe writes it: %v", err)
	}
	if _, err := os.Stat(frozenPath); !os.IsNotExist(err) {
		t.Fatalf("test unexpectedly created/changed the frozen output path: %v", err)
	}
}
