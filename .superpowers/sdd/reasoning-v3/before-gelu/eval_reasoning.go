package main

import (
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

type ReasonCase struct {
	ID              string   `json:"id"`
	Task            string   `json:"task"`
	Difficulty      string   `json:"difficulty"`
	Question        string   `json:"question"`
	Answer          string   `json:"answer"`
	Group           string   `json:"group"`
	Template        int      `json:"template"`
	Source          string   `json:"source,omitempty"`
	SourceVersion   string   `json:"source_version,omitempty"`
	License         string   `json:"license,omitempty"`
	SceneGroup      string   `json:"scene_group,omitempty"`
	Facts           []string `json:"facts,omitempty"`
	Rules           []string `json:"rules,omitempty"`
	Support         []string `json:"support,omitempty"`
	ProofDepth      *int     `json:"proof_depth,omitempty"`
	DistractorCount *int     `json:"distractor_count,omitempty"`
	TemplateFamily  string   `json:"template_family,omitempty"`
	Split           string   `json:"split,omitempty"`
	ParentID        string   `json:"parent_id,omitempty"`
	Variant         string   `json:"variant,omitempty"`
	InputChanged    *bool    `json:"input_changed,omitempty"`
	FactScene       string   `json:"fact_scene,omitempty"`
}
type ReasonResult struct {
	Case          ReasonCase `json:"case"`
	Generated     string     `json:"generated"`
	Predicted     string     `json:"predicted"`
	Correct       bool       `json:"correct"`
	Error         string     `json:"error,omitempty"`
	UnknownChars  int        `json:"unknown_chars"`
	FallbackRunes int        `json:"fallback_runes,omitempty"`
	Millis        int64      `json:"milliseconds"`
	StopReason    string     `json:"stop_reason"`
	Tokens        int        `json:"generated_tokens"`
}
type ReasonScore struct {
	Correct int `json:"correct"`
	Total   int `json:"total"`
	Format  int `json:"format"`
	Unknown int `json:"unknown_chars"`
}

func parseReasonAnswer(text string) (string, error) {
	if strings.ContainsAny(text, "\r\n") || !strings.HasPrefix(text, "推导：") || strings.Count(text, "推导：") != 1 || strings.Count(text, "；答案：") != 1 || strings.Count(text, "答案：") != 1 {
		return "", fmt.Errorf("invalid output fields")
	}
	parts := strings.SplitN(text, "；答案：", 2)
	if strings.TrimSpace(strings.TrimPrefix(parts[0], "推导：")) == "" {
		return "", fmt.Errorf("empty reasoning")
	}
	a := strings.TrimSpace(parts[1])
	if strings.HasSuffix(a, "。") {
		a = strings.TrimSuffix(a, "。")
	} else if strings.HasSuffix(a, ".") {
		a = strings.TrimSuffix(a, ".")
	}
	a = strings.TrimSpace(a)
	if a == "" || strings.ContainsAny(a, "。.；;：:!?！？,， \t") {
		return "", fmt.Errorf("invalid answer field")
	}
	return a, nil
}

func parseDecodedReason(text string, status decodeStatus) (string, error) {
	if status.Reason != "stop" {
		return "", fmt.Errorf("output limit reached without stop token")
	}
	return parseReasonAnswer(text)
}

type groupScore struct {
	Correct int `json:"correct_groups"`
	Total   int `json:"total_groups"`
	Partial int `json:"partial_groups"`
}

type sceneProgress struct {
	Evaluated int `json:"evaluated"`
	Expected  int `json:"expected"`
}

// Compare selected predictions with all questions supplied in the source file.
func sceneConsistency(cases []ReasonCase, results []ReasonResult) (map[string]groupScore, map[string]sceneProgress) {
	type key struct{ task, group string }
	type counts struct {
		sceneProgress
		correct int
	}
	groups := map[key]counts{}
	for _, c := range cases {
		if c.Group == "" {
			continue
		}
		k := key{c.Task, c.Group}
		g := groups[k]
		g.Expected++
		groups[k] = g
	}
	for _, r := range results {
		if r.Case.Group == "" {
			continue
		}
		k := key{r.Case.Task, r.Case.Group}
		g := groups[k]
		g.Evaluated++
		if r.Correct {
			g.correct++
		}
		groups[k] = g
	}
	scores := map[string]groupScore{}
	partial := map[string]sceneProgress{}
	for k, g := range groups {
		if g.Evaluated == 0 {
			continue
		}
		s := scores[k.task]
		if g.Evaluated == g.Expected {
			s.Total++
			if g.correct == g.Expected {
				s.Correct++
			}
		} else {
			s.Partial++
			partial[k.task+"/"+k.group] = g.sceneProgress
		}
		scores[k.task] = s
	}
	return scores, partial
}

func evalReasoningCommand(args []string) error {
	fs := flag.NewFlagSet("eval-reasoning", flag.ContinueOnError)
	file := fs.String("model", "out/reasoning-4k.json", "checkpoint")
	casesFile := fs.String("cases", "data/reasoning/dev.jsonl", "evaluation JSONL")
	personaFile := fs.String("persona", "data/persona/rabbit.json", "persona")
	training := fs.String("training", "data/reasoning/train.jsonl", "training data for majority baseline only")
	out := fs.String("out", "out/reasoning-eval.json", "report")
	tokens := fs.Int("tokens", 64, "output limit; reaching it is failure")
	limit := fs.Int("limit", 0, "maximum selected cases; 0=all")
	perGroup := fs.Int("per-group", 0, "maximum per task/difficulty; 0=all")
	task := fs.String("task", "", "optional task filter")
	difficulty := fs.String("difficulty", "", "optional difficulty filter")
	random := fs.Bool("random", false, "replace checkpoint weights with random seed42 baseline")
	answerFormat := fs.String("answer-format", "proof", "strict output protocol: proof or direct")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *tokens < 1 || *limit < 0 || *perGroup < 0 || (*answerFormat != "proof" && *answerFormat != "direct") {
		return fmt.Errorf("invalid evaluation arguments")
	}
	p, err := loadPersona(*personaFile)
	if err != nil {
		return err
	}
	m, tok, err := LoadCheckpoint(*file)
	if err != nil {
		return err
	}
	if *random {
		m, err = NewGPT(m.Config, 42)
		if err != nil {
			return err
		}
	}
	cases, err := readJSONL[ReasonCase](*casesFile)
	if err != nil {
		return err
	}
	train, err := readJSONL[ReasonCase](*training)
	if err != nil {
		return err
	}
	frequency := map[string]map[string]int{}
	for _, c := range train {
		if frequency[c.Task] == nil {
			frequency[c.Task] = map[string]int{}
		}
		frequency[c.Task][c.Answer]++
	}
	majority := map[string]string{}
	for task, counts := range frequency {
		var keys []string
		for label := range counts {
			keys = append(keys, label)
		}
		sort.Strings(keys)
		for _, label := range keys {
			if majority[task] == "" || counts[label] > counts[majority[task]] {
				majority[task] = label
			}
		}
	}
	results := []ReasonResult{}
	scores := map[string]ReasonScore{}
	baseline := map[string]ReasonScore{}
	confusion := map[string]map[string]int{}
	depthScores := map[string]ReasonScore{}
	generateReply := replyStatus
	if *answerFormat == "direct" {
		generateReply = replyRawStatus
	}
	start := time.Now()
	for _, c := range cases {
		if *task != "" && c.Task != *task || *difficulty != "" && c.Difficulty != *difficulty {
			continue
		}
		if *limit > 0 && len(results) >= *limit {
			break
		}
		if *perGroup > 0 && scores[c.Task+"/"+c.Difficulty].Total >= *perGroup {
			continue
		}
		r := ReasonResult{Case: c}
		for _, ch := range c.Question {
			if _, ok := tok.ids[ch]; !ok {
				if tok.ByteFallback {
					r.FallbackRunes++
				} else {
					r.UnknownChars++
				}
			}
		}
		then := time.Now()
		var status decodeStatus
		r.Generated, err = generateReply(m, tok, p, nil, c.Question, *tokens, 1, 42, true, &status)
		r.StopReason, r.Tokens = status.Reason, status.Generated
		r.Millis = time.Since(then).Milliseconds()
		if err == nil {
			if *answerFormat == "direct" {
				if status.Reason != "stop" {
					err = fmt.Errorf("output limit reached without stop token")
				} else {
					r.Predicted, err = parseDirectReasonAnswer(r.Generated)
				}
			} else {
				r.Predicted, err = parseDecodedReason(r.Generated, status)
			}
		}
		if err != nil {
			r.Error = err.Error()
		}
		r.Correct = err == nil && r.Predicted == c.Answer
		key := c.Task + "/" + c.Difficulty
		s := scores[key]
		s.Total++
		s.Unknown += r.UnknownChars
		if r.Error == "" {
			s.Format++
		}
		if r.Correct {
			s.Correct++
		}
		scores[key] = s
		if c.ProofDepth != nil {
			depthKey := fmt.Sprintf("%s/depth-%d", c.Task, *c.ProofDepth)
			d := depthScores[depthKey]
			d.Total++
			d.Unknown += r.UnknownChars
			if r.Error == "" {
				d.Format++
			}
			if r.Correct {
				d.Correct++
			}
			depthScores[depthKey] = d
		}
		b := baseline[key]
		b.Total++
		if majority[c.Task] == c.Answer {
			b.Correct++
		}
		baseline[key] = b
		if confusion[c.Answer] == nil {
			confusion[c.Answer] = map[string]int{}
		}
		pred := r.Predicted
		if r.Error != "" {
			pred = "<invalid>"
		}
		confusion[c.Answer][pred]++
		results = append(results, r)
		if len(results)%100 == 0 {
			fmt.Printf("evaluated=%d elapsed=%s\n", len(results), time.Since(start).Round(time.Millisecond))
		}
	}
	if len(results) == 0 {
		return fmt.Errorf("no selected evaluation cases")
	}
	groupScores, partialGroups := sceneConsistency(cases, results)
	hashes := map[string]string{}
	for _, path := range []string{*file, *casesFile, *training, *personaFile} {
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		hashes[path] = fmt.Sprintf("%x", sha256.Sum256(data))
	}
	report := struct {
		Model            string                    `json:"model"`
		Random           bool                      `json:"random_baseline"`
		Cases            string                    `json:"cases"`
		Decode           string                    `json:"decode"`
		AnswerFormat     string                    `json:"answer_format"`
		Groups           map[string]groupScore     `json:"scene_consistency"`
		PartialGroups    map[string]sceneProgress  `json:"partial_scenes,omitempty"`
		ProofDepthScores map[string]ReasonScore    `json:"proof_depth_scores,omitempty"`
		Seconds          float64                   `json:"seconds"`
		Scores           map[string]ReasonScore    `json:"scores"`
		Majority         map[string]ReasonScore    `json:"majority_baseline"`
		Confusion        map[string]map[string]int `json:"confusion"`
		Results          []ReasonResult            `json:"results"`
		Hashes           map[string]string         `json:"sha256"`
		Config           Config                    `json:"config"`
	}{*file, *random, *casesFile, "argmax; BOS excluded; EOS/newline stop; random model seed42", *answerFormat, groupScores, partialGroups, depthScores, time.Since(start).Seconds(), scores, baseline, confusion, results, hashes, m.Config}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	if err = os.MkdirAll(filepath.Dir(*out), 0755); err != nil {
		return err
	}
	if err = os.WriteFile(*out, data, 0644); err != nil {
		return err
	}
	keys := []string{}
	for key := range scores {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	for _, key := range keys {
		s := scores[key]
		fmt.Printf("%s correct=%d/%d format=%d unknown=%d\n", key, s.Correct, s.Total, s.Format, s.Unknown)
	}
	fmt.Printf("report=%s\n", *out)
	return nil
}
