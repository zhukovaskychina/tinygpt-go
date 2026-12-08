//go:build ignore

// Run from the TinyGPT project root with go run scripts/audit_training_sampling.go.
// Reconstruct only the fresh-Adam C7 train-chat sampling stream. The program
// reads provenance and the training JSONL; it never executes the binary.
package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"debug/buildinfo"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
)

const executable = "out/tinygpt-v3-loss.exe"
const runner = "scripts/_archive/2026-11-29-go-trainer/train-reasoning-fixed-stage.ps1"

var pinned = map[string]string{
	executable: "c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5",
	runner:     "f86ed3510ef4b281d7e1b8fcb3586b46ad7c9ef00bd0a9d1a03546fa76814874",
	".superpowers/sdd/reasoning-v3/before-alibi/chat_cli.go": "424510c3f883e905d404d71d55bf78159a7b41d811ed4c003bafe089d85e1bf5",
	"chat_cli.go":       "a3c9eb6a511887f090c0b738064afcc9b3da28dafee6fc0323a07a340b6b194c",
	"training_state.go": "49933e28c948fbce0797e5553ec077e867ae386ca2408a76a768ebdeb4169971",
}

type row struct{ ID, Category, Answer, Task, Split string }

type categoryStats struct {
	Rows   int `json:"source_rows"`
	Draws  int `json:"draws"`
	Unique int `json:"unique_ids_seen"`
	Min    int `json:"min_exposure_including_zero"`
	Max    int `json:"max_exposure"`
}
type counts struct {
	Rows       int                      `json:"source_rows"`
	Draws      int                      `json:"draws"`
	Unique     int                      `json:"unique_ids_seen"`
	Categories map[string]categoryStats `json:"categories"`
	Classes    map[string]int           `json:"class_draws"`
	Sequence   string                   `json:"ordered_ids_sha256_lf"`
}

func replay(rows []row, steps, batch int, rng *rand.Rand) (counts, error) {
	var result counts
	if len(rows) == 0 || steps <= 0 || batch <= 0 || steps > math.MaxInt/batch {
		return result, fmt.Errorf("require rows and a positive, representable steps * batch")
	}
	groups := map[string][]int{}
	seen := map[string]bool{}
	for i, r := range rows {
		if r.ID == "" || strings.ContainsAny(r.ID, "\r\n") || r.Category == "" || r.Answer == "" || seen[r.ID] {
			return result, fmt.Errorf("row %d has duplicate/invalid ID or empty category/answer", i+1)
		}
		seen[r.ID] = true
		groups[r.Category] = append(groups[r.Category], i)
	}
	names := make([]string, 0, len(groups))
	for name := range groups {
		names = append(names, name)
	}
	sort.Strings(names)
	exposure := make([]int, len(rows))
	result = counts{Rows: len(rows), Draws: steps * batch, Categories: map[string]categoryStats{}, Classes: map[string]int{}}
	sequence := sha256.New()
	for step := 0; step < steps; step++ {
		for i := 0; i < batch; i++ {
			// Use Intn itself for rejection of over-range raw words and power-of-two handling.
			group := groups[names[rng.Intn(len(names))]]
			index := group[rng.Intn(len(group))]
			exposure[index]++
			result.Classes[rows[index].Answer]++
			fmt.Fprintln(sequence, rows[index].ID)
		}
	}
	for _, name := range names {
		group := groups[name]
		c := categoryStats{Rows: len(group), Min: math.MaxInt}
		for _, i := range group {
			n := exposure[i]
			c.Draws += n
			if n > 0 {
				c.Unique++
			}
			c.Min = min(c.Min, n)
			c.Max = max(c.Max, n)
		}
		result.Unique += c.Unique
		result.Categories[name] = c
	}
	result.Sequence = fmt.Sprintf("%x", sequence.Sum(nil))
	return result, nil
}

func fileHash(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err = io.Copy(h, f); err != nil {
		return "", err
	}
	return fmt.Sprintf("%x", h.Sum(nil)), nil
}
func readJSON(path string, target any) (string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	return fmt.Sprintf("%x", sha256.Sum256(data)), json.Unmarshal(data, target)
}

type contract struct {
	SHA      map[string]string `json:"sha256"`
	Steps    int               `json:"max_steps"`
	Interval int               `json:"eval_every"`
	Batch    int               `json:"batch"`
	Seed     int64             `json:"seed"`
	Fresh    bool              `json:"fresh_adam"`
}
type manifestEntry struct {
	SHA         string `json:"sha256"`
	Rows        int
	Task, Split string
}
type options struct {
	data, manifest, contract, out string
	steps, batch                  int
	seed                          int64
}

func audit(o options) error {
	if o.data == "" || o.manifest == "" || o.contract == "" || o.out == "" {
		return fmt.Errorf("require -data, -manifest, -contract and -out")
	}
	hashes := map[string]string{}
	for p, want := range pinned {
		got, err := fileHash(p)
		if err != nil {
			return err
		}
		if got != want {
			return fmt.Errorf("pinned source/executable/runner changed: %s", p)
		}
		hashes[p] = got
	}
	info, err := buildinfo.ReadFile(executable)
	if err != nil {
		return err
	}
	if info.GoVersion != runtime.Version() {
		return fmt.Errorf("use frozen binary Go version %s (running %s)", info.GoVersion, runtime.Version())
	}
	var c contract
	hashes[o.contract], err = readJSON(o.contract, &c)
	if err != nil {
		return err
	}
	if !c.Fresh || c.Interval != c.Steps || c.Steps != o.steps || c.Seed != o.seed || c.Batch != o.batch {
		return fmt.Errorf("require a matching fresh starts, one fixed-block contract (steps/batch/seed)")
	}
	var m struct{ Files map[string]manifestEntry }
	hashes[o.manifest], err = readJSON(o.manifest, &m)
	if err != nil {
		return err
	}
	relative, err := filepath.Rel(filepath.Dir(o.manifest), o.data)
	if err != nil {
		return err
	}
	entry, ok := m.Files[filepath.ToSlash(relative)]
	if !ok || entry.Split != "train" || entry.Task == "" {
		return fmt.Errorf("dataset is not a manifest-bound training split")
	}
	raw, err := os.ReadFile(o.data)
	if err != nil {
		return err
	}
	hashes[o.data] = fmt.Sprintf("%x", sha256.Sum256(raw))
	if hashes[o.data] != entry.SHA {
		return fmt.Errorf("training JSONL hash does not match manifest")
	}
	for _, p := range []string{executable, runner, o.data, o.manifest} {
		if hashes[p] != c.SHA[filepath.ToSlash(filepath.Clean(p))] {
			return fmt.Errorf("contract digest mismatch for %s (supply project-relative paths)", p)
		}
	}
	var rows []row
	lines := bufio.NewScanner(bytes.NewReader(raw))
	lines.Buffer(make([]byte, 4096), 1<<22)
	for lines.Scan() {
		line := bytes.TrimSpace(lines.Bytes())
		if len(line) == 0 {
			continue
		}
		var r row
		if err := json.Unmarshal(line, &r); err != nil {
			return err
		}
		if r.Task != entry.Task || r.Split != "train" {
			return fmt.Errorf("task/fold mismatch")
		}
		rows = append(rows, r)
	}
	if err := lines.Err(); err != nil {
		return err
	}
	if len(rows) != entry.Rows {
		return fmt.Errorf("dataset row count mismatch")
	}
	results, err := replay(rows, o.steps, o.batch, rand.New(rand.NewSource(o.seed)))
	if err != nil {
		return err
	}
	script := "scripts/audit_training_sampling.go"
	hashes[script], err = fileHash(script)
	if err != nil {
		return err
	}
	report := struct {
		Method string            `json:"method"`
		Scope  string            `json:"scope"`
		Go     string            `json:"go_version"`
		Task   string            `json:"task"`
		Steps  int               `json:"steps"`
		Batch  int               `json:"batch"`
		Seed   int64             `json:"seed"`
		Hashes map[string]string `json:"sha256"`
		counts
	}{"Deterministic reconstruction of a fresh C7 train-chat stream from sorted categories, file-order rows and Go math/rand.Intn. Counts are conditional on completion of the contracted updates; they are not runtime instrumentation.",
		"Random training batches only. Loss-monitor examples, evaluation and full-batch head-only updates are excluded.", runtime.Version(), entry.Task, o.steps, o.batch, o.seed, hashes, results}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	out, err := os.OpenFile(o.out, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
	if err != nil {
		return err
	}
	_, err = out.Write(append(data, '\n'))
	closeErr := out.Close()
	if err != nil {
		return err
	}
	return closeErr
}

func main() {
	var o options
	flag.StringVar(&o.data, "data", "", "project-relative training JSONL")
	flag.StringVar(&o.manifest, "manifest", "", "project-relative dataset manifest")
	flag.StringVar(&o.contract, "contract", "", "project-relative restart contract")
	flag.StringVar(&o.out, "out", "", "exclusive new JSON sidecar")
	flag.IntVar(&o.steps, "steps", 1500, "updates in this fresh block")
	flag.IntVar(&o.batch, "batch", 8, "draws per update")
	flag.Int64Var(&o.seed, "seed", 42, "fresh training sampler seed")
	flag.Parse()
	if flag.NArg() != 0 {
		fmt.Fprintln(os.Stderr, "unexpected positional arguments")
		os.Exit(1)
	}
	if err := audit(o); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
