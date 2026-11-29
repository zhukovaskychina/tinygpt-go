//go:build ignore

// Reconstruct the exact fresh-Adam train-chat row sampling for the fixed v4
// seed contrast. This is an offline audit; it never loads or updates a model.
package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"hash"
	"io"
	"math/rand"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

type row struct {
	ID       string `json:"id"`
	Category string `json:"category"`
	Task     string `json:"task"`
	Answer   string `json:"answer"`
	Group    string `json:"group"`
}

type counts struct {
	Rows             int            `json:"rows"`
	Draws            int            `json:"draws"`
	DrawsByTask      map[string]int `json:"draws_by_task"`
	DrawsByTaskLabel map[string]int `json:"draws_by_task_label"`
	UniqueRows       int            `json:"unique_rows"`
	UniqueByTask     map[string]int `json:"unique_rows_by_task"`
	UniqueGroups     map[string]int `json:"unique_groups_by_task"`
	SequenceSHA256   string         `json:"sampled_row_id_sequence_sha256_lf"`
}

func fileSHA(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func writeHashLine(h hash.Hash, id string) {
	_, _ = io.WriteString(h, id+"\n")
}

func replay(rows []row, seed int64, steps, batch int) counts {
	groups := map[string][]int{}
	for i, r := range rows {
		groups[r.Category] = append(groups[r.Category], i)
	}
	categories := make([]string, 0, len(groups))
	for category := range groups {
		categories = append(categories, category)
	}
	sort.Strings(categories)
	rng := rand.New(rand.NewSource(seed))
	exposure := make([]int, len(rows))
	taskRows, taskGroups := map[string]map[string]bool{}, map[string]map[string]bool{}
	out := counts{
		Rows: len(rows), Draws: steps * batch,
		DrawsByTask: map[string]int{}, DrawsByTaskLabel: map[string]int{},
		UniqueByTask: map[string]int{}, UniqueGroups: map[string]int{},
	}
	h := sha256.New()
	for draw := 0; draw < out.Draws; draw++ {
		category := categories[rng.Intn(len(categories))]
		indices := groups[category]
		index := indices[rng.Intn(len(indices))]
		r := rows[index]
		exposure[index]++
		out.DrawsByTask[r.Task]++
		out.DrawsByTaskLabel[r.Task+"/"+r.Answer]++
		if taskRows[r.Task] == nil {
			taskRows[r.Task] = map[string]bool{}
			taskGroups[r.Task] = map[string]bool{}
		}
		taskRows[r.Task][r.ID] = true
		taskGroups[r.Task][r.Group] = true
		writeHashLine(h, r.ID)
	}
	for i, n := range exposure {
		if n > 0 {
			out.UniqueRows++
			_ = i
		}
	}
	for task, seen := range taskRows {
		out.UniqueByTask[task] = len(seen)
		out.UniqueGroups[task] = len(taskGroups[task])
	}
	out.SequenceSHA256 = hex.EncodeToString(h.Sum(nil))
	return out
}

func main() {
	data := flag.String("data", "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl", "fixed v4 train JSONL")
	output := flag.String("out", "out/reasoning-expansion/v4-seed-contrast-v1/sampling-audit.json", "new output JSON path")
	steps := flag.Int("steps", 500, "updates per arm")
	batch := flag.Int("batch", 8, "batch size")
	flag.Parse()
	if *steps <= 0 || *batch <= 0 {
		panic("steps and batch must be positive")
	}
	if _, err := os.Stat(*output); err == nil {
		panic("preserve existing audit artifact: " + *output)
	}
	dataSHA, err := fileSHA(*data)
	if err != nil {
		panic(err)
	}
	f, err := os.Open(*data)
	if err != nil {
		panic(err)
	}
	defer f.Close()
	scanner := bufio.NewScanner(f)
	scanner.Buffer(make([]byte, 4096), 4<<20)
	var rows []row
	for line := 1; scanner.Scan(); line++ {
		var r row
		if err := json.Unmarshal(scanner.Bytes(), &r); err != nil {
			panic(fmt.Errorf("line %d: %w", line, err))
		}
		if r.ID == "" || r.Category == "" || r.Task == "" || r.Answer == "" || r.Group == "" {
			panic(fmt.Errorf("line %d has missing sampling metadata", line))
		}
		rows = append(rows, r)
	}
	if err := scanner.Err(); err != nil {
		panic(err)
	}
	result := map[string]any{
		"schema": "v4-exact-train-chat-sampling-replay-v1",
		"data_path": strings.ReplaceAll(*data, "\\", "/"),
		"data_sha256": dataSHA,
		"sampler": "same train-chat algorithm: sorted categories, uniform category then uniform row; Go math/rand with fresh seed",
		"steps": *steps,
		"batch": *batch,
		"arms": map[string]any{
			"seed42": replay(rows, 42, *steps, *batch),
			"seed43": replay(rows, 43, *steps, *batch),
		},
		"limitations": []string{
			"Reconstructs row/class exposure and order only; it does not reproduce gradient magnitudes or optimizer interactions.",
			"The loss monitor sample uses an independent RNG instance and does not consume the training sampler stream.",
		},
	}
	if err := os.MkdirAll(filepath.Dir(*output), 0755); err != nil {
		panic(err)
	}
	b, err := json.MarshalIndent(result, "", "  ")
	if err != nil {
		panic(err)
	}
	if err := os.WriteFile(*output, append(b, '\n'), 0644); err != nil {
		panic(err)
	}
	fmt.Println(*output)
}
