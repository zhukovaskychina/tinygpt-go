// Offline semantics-preserving probes of already opened examples. Not training
// data or a fresh blind benchmark, and never imported by chat inference.
package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

func readString(row map[string]json.RawMessage, key string) string {
	var s string
	json.Unmarshal(row[key], &s)
	return s
}
func put(row map[string]json.RawMessage, key string, value any) { row[key], _ = json.Marshal(value) }
func transform(source map[string]json.RawMessage, variant string, amount int) (map[string]json.RawMessage, error) {
	row := map[string]json.RawMessage{}
	for k, v := range source {
		row[k] = append([]byte{}, v...)
	}
	question := readString(row, "question")
	if question == "" || readString(row, "id") == "" {
		return nil, fmt.Errorf("missing question/id")
	}
	var replace func(string) string
	name := variant
	switch variant {
	case "prefix":
		if amount < 1 || amount > 16 {
			return nil, fmt.Errorf("prefix amount in [1,16]")
		}
		replace = func(s string) string { return s }
		question = strings.Repeat("请问，", amount) + question
		name = fmt.Sprintf("prefix-%d", amount)
	case "renamed":
		names := []rune("甲乙丙丁戊己庚辛")
		pairs := []string{}
		for i, n := range names {
			pairs = append(pairs, string(n), string(names[(i+1)%len(names)]))
		}
		places := []string{"厨房", "卧室", "教室", "花园", "客厅", "书房"}
		for i, p := range places {
			pairs = append(pairs, p, places[(i+1)%len(places)])
		}
		replace = strings.NewReplacer(pairs...).Replace
		question = replace(question)
	default:
		return nil, fmt.Errorf("unknown probe")
	}
	var messages []struct {
		Role    string `json:"role"`
		Content string `json:"content"`
	}
	if err := json.Unmarshal(row["messages"], &messages); err != nil || len(messages) != 2 || messages[0].Content != readString(source, "question") {
		return nil, fmt.Errorf("expected one matching dialog pair")
	}
	messages[0].Content = question
	put(row, "messages", messages)
	put(row, "question", question)
	put(row, "parent_id", readString(source, "id"))
	put(row, "id", readString(source, "id")+"-"+name)
	put(row, "variant", name)
	put(row, "input_changed", question != readString(source, "question"))
	put(row, "source_version", "diagnostic-probes-v3")
	for _, key := range []string{"query_a", "query_b"} {
		if row[key] != nil {
			put(row, key, replace(readString(row, key)))
		}
	}
	for _, key := range []string{"facts", "rules"} {
		if row[key] == nil {
			continue
		}
		var values []string
		if err := json.Unmarshal(row[key], &values); err != nil {
			return nil, err
		}
		for i := range values {
			values[i] = replace(values[i])
		}
		put(row, key, values)
	}
	// Source identity remains separately available; these probes cannot be used
	// as independently split worlds merely because their displayed names changed.
	put(row, "source_fact_scene", readString(source, "fact_scene"))
	if variant == "renamed" {
		var facts []string
		json.Unmarshal(row["facts"], &facts)
		for i, fact := range facts {
			if person, choices, ok := strings.Cut(fact, "只能在"); ok {
				options := strings.Split(strings.TrimSuffix(choices, "。"), "或")
				sort.Strings(options)
				facts[i] = person + "只能在" + strings.Join(options, "或") + "。"
			}
		}
		sort.Strings(facts)
		put(row, "fact_scene", fmt.Sprintf("%s/%x", readString(row, "task"), sha256.Sum256([]byte(readString(row, "task")+"/"+strings.Join(facts, "")))))
	}
	return row, nil
}

func run(input, out, variant string, amount int, vocabFile string) error {
	if _, err := os.Stat(out); err == nil {
		return fmt.Errorf("preserving existing probe %s", out)
	} else if !os.IsNotExist(err) {
		return err
	}
	data, err := os.ReadFile(input)
	if err != nil {
		return err
	}
	vocabBytes, err := os.ReadFile(vocabFile)
	if err != nil {
		return err
	}
	var cp struct {
		Vocabulary string `json:"vocabulary"`
	}
	if err = json.Unmarshal(vocabBytes, &cp); err != nil {
		return err
	}
	allowed := map[rune]bool{}
	for _, c := range cp.Vocabulary {
		allowed[c] = true
	}
	var output bytes.Buffer
	encoder := json.NewEncoder(&output)
	scanner := bufio.NewScanner(bytes.NewReader(data))
	scanner.Buffer(make([]byte, 4096), 1<<20)
	rows := 0
	for scanner.Scan() {
		var row map[string]json.RawMessage
		if err = json.Unmarshal(scanner.Bytes(), &row); err != nil {
			return err
		}
		derived, err := transform(row, variant, amount)
		if err != nil {
			return err
		}
		for _, c := range readString(derived, "question") {
			if !allowed[c] {
				return fmt.Errorf("OOV %q", c)
			}
		}
		if err = encoder.Encode(derived); err != nil {
			return err
		}
		rows++
	}
	if err = scanner.Err(); err != nil {
		return err
	}
	if rows == 0 {
		return fmt.Errorf("empty probe")
	}
	if err = os.MkdirAll(filepath.Dir(out), 0755); err != nil {
		return err
	}
	file, err := os.OpenFile(out, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		return err
	}
	_, err = file.Write(output.Bytes())
	closeErr := file.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	fmt.Printf("probe rows=%d variant=%s amount=%d input_sha256=%x output_sha256=%x\n", rows, variant, amount, sha256.Sum256(data), sha256.Sum256(output.Bytes()))
	return nil
}
func main() {
	input := flag.String("input", "", "opened source JSONL")
	out := flag.String("out", "", "new probe JSONL")
	variant := flag.String("variant", "renamed", "renamed or prefix")
	amount := flag.Int("amount", 1, "neutral prefix repetitions")
	vocab := flag.String("vocabulary-checkpoint", "out/reasoning-4k.json", "fixed character inventory")
	flag.Parse()
	if *input == "" || *out == "" || flag.NArg() != 0 {
		fmt.Fprintln(os.Stderr, "input/out required")
		os.Exit(1)
	}
	if err := run(*input, *out, *variant, *amount, *vocab); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
