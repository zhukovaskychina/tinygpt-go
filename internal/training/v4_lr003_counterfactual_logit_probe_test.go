package training

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"tinygpt/internal/data"
)

// This diagnostic records the three answer-token logits at a fixed generated
// answer prefix. It does not train, generate a response, route a prompt, or
// change an answer. Keep its report separate from the earlier v1 probe.
func TestV4LR003CounterfactualLogitProbe(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", "out/reasoning-expansion/fact-dependence-logits-v2/lr003-report.json")
	if _, err := os.Stat(output); err == nil {
		t.Fatalf("preserve existing probe output: %s", output)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	checkpoints := map[string]string{
		"original-33":           "out/reasoning-4k.json",
		"v4-seed42-lr0008":      "out/reasoning-expansion/v4-answer-span-balance-v1/control-step000500.json",
		"v4-seed42-lr0003-500":  "out/reasoning-expansion/v4-lr003-contrast-v1/step000500.json",
		"v4-seed42-lr0003-1000": "out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json",
	}
	paths := map[string]string{
		"size":        "data/reasoning-expansion/v4-all-kinds-v2/size-test.proof.jsonl",
		"information": "data/reasoning-expansion/v4-all-kinds-v2/information-test.proof.jsonl",
	}
	report := v4CounterfactualLogitReport{
		Schema:        "fixed-checkpoint-counterfactual-class-logit-probe-v2",
		ProbeContract: "For exact shared final-query strings with multiple gold labels, record raw next-token logits for 是/否/无 after the fixed proof answer prefix. No generation, training, routing, or answer correction.",
		Checkpoints:   map[string]map[string]any{},
		DataFiles:     map[string]map[string]string{},
		Tasks:         map[string]map[string]v4DecisionLogitSummary{},
		Limitations: []string{
			"This observes only the first answer character; it does not validate the complete multi-character 无法确定 answer or generated rationale.",
			"Rows and pair combinations sharing a final query are correlated.",
			"The v4 test inputs were previously opened and are used here only for diagnosis, not blind evaluation.",
			"Changed logits show sensitivity but do not alone prove the model used the relevant fact correctly or learned transferable reasoning.",
		},
	}
	for checkpointName, checkpointPath := range checkpoints {
		model, tok, loadErr := LoadCheckpoint(checkpointPath)
		if loadErr != nil {
			t.Fatalf("%s: %v", checkpointName, loadErr)
		}
		checkpointHash, hashErr := v4LogitHashFile(checkpointPath)
		if hashErr != nil {
			t.Fatal(hashErr)
		}
		report.Checkpoints[checkpointName] = map[string]any{
			"path": checkpointPath, "sha256": checkpointHash, "config": model.Config,
			"parameters": len(model.Parameters),
		}
		report.Tasks[checkpointName] = map[string]v4DecisionLogitSummary{}
		for task, dataPath := range paths {
			summary, rawData, probeErr := v4CounterfactualLogitTask(t, checkpointPath, task, dataPath, model, tok, persona)
			if probeErr != nil {
				t.Fatalf("%s %s: %v", checkpointName, task, probeErr)
			}
			report.Tasks[checkpointName][task] = summary
			if report.DataFiles[task] == nil {
				report.DataFiles[task] = map[string]string{"path": dataPath, "sha256": v4ProbeSHA(rawData)}
			}
			fmt.Printf("logit probe %s %s: rows %d/%d, groups %d/%d, different-gold pairs %d/%d, gold margin %.4f\n",
				checkpointName, task, summary.Rows.Correct, summary.Rows.Total,
				summary.CompleteQueryGroups.Correct, summary.CompleteQueryGroups.Total,
				summary.DifferentGoldPairs.Correct, summary.DifferentGoldPairs.Total, summary.MeanGoldMargin)
		}
	}
	if err := os.MkdirAll(filepath.Dir(output), 0755); err != nil {
		t.Fatal(err)
	}
	file, err := os.OpenFile(output, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	encoder := json.NewEncoder(file)
	encoder.SetIndent("", "  ")
	if err = encoder.Encode(report); err != nil {
		file.Close()
		t.Fatal(err)
	}
	if err = file.Close(); err != nil {
		t.Fatal(err)
	}
	fmt.Printf("logit probe report: %s\n", output)
}
