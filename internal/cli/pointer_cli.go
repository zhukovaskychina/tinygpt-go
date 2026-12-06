package cli

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"tinygpt/internal/data"
	"tinygpt/internal/pointer"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

type pointerCase struct {
	ID        string `json:"id"`
	Task      string `json:"task"`
	Question  string `json:"question"`
	Source    string `json:"source"`
	Answer    string `json:"answer"`
	Predicted string `json:"predicted"`
	Span      []int  `json:"span,omitempty"`
	Correct   bool   `json:"correct"`
}

type pointerReport struct {
	Model   string        `json:"model"`
	Head    string        `json:"head"`
	Cases   string        `json:"cases"`
	Total   int           `json:"total"`
	Correct int           `json:"correct"`
	Results []pointerCase `json:"results"`
}

func extractEntityCommand(args []string) error {
	fs := flag.NewFlagSet("extract-entity", flag.ContinueOnError)
	modelPath := fs.String("model", "out/pointer-export/model.tgpt", "joint model checkpoint")
	headPath := fs.String("head", "out/pointer-export/head.json", "pointer head JSON")
	casesPath := fs.String("cases", "data/l0-admin-entities/v4-multitemplate/plain/dev-new-all.jsonl", "ReasonCase JSONL")
	outPath := fs.String("out", "out/pointer-go/report.json", "report JSON")
	personaPath := fs.String("persona", "data/persona/rabbit.json", "persona JSON")
	task := fs.String("task", "l0-t10", "task filter")
	limit := fs.Int("limit", 0, "maximum cases; 0=all")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *limit < 0 {
		return fmt.Errorf("invalid extract-entity arguments")
	}
	persona, err := data.LoadPersona(*personaPath)
	if err != nil {
		return err
	}
	m, tok, err := training.LoadCheckpoint(*modelPath)
	if err != nil {
		return err
	}
	head, err := pointer.LoadHead(*headPath)
	if err != nil {
		return err
	}
	cases, err := data.ReadJSONL[data.ReasonCase](*casesPath)
	if err != nil {
		return err
	}
	report := pointerReport{Model: *modelPath, Head: *headPath, Cases: *casesPath}
	prefix := persona.Prefix()
	// Pointer offsets refer to the exact source text. Reject historical course
	// markers here rather than silently rewriting the source and its offsets.
	if err := data.ValidateNoTaskMarkers(prefix); err != nil {
		return err
	}
	for _, c := range cases {
		if *task != "" && c.Task != *task {
			continue
		}
		if *limit > 0 && report.Total >= *limit {
			break
		}
		if err := data.ValidateNoTaskMarkers(c.Question); err != nil {
			return fmt.Errorf("case %s: %w", c.ID, err)
		}
		i := strings.Index(c.Question, "原文：")
		j := strings.Index(c.Question, "\n问题：")
		if i < 0 || j < 0 || j <= i+len("原文：") {
			report.Results = append(report.Results, pointerCase{ID: c.ID, Task: c.Task, Question: c.Question, Answer: c.Answer})
			report.Total++
			continue
		}
		source := c.Question[i+len("原文：") : j]
		prompt := prefix + "问：" + c.Question + "\n" + "答："
		promptIDs, err := tok.EncodeUnknown(prompt)
		if err != nil {
			return err
		}
		ids := append([]int{tokenizer.BOS}, promptIDs...)
		hidden, err := m.Hidden(ids)
		if err != nil {
			return err
		}
		sourceStart := 1 + len([]rune(prefix)) + len([]rune("问：")) + len([]rune("原文：")) // +1 for BOS
		sourceEnd := sourceStart + len([]rune(source))
		_, spans, err := head.Predict(hidden, len(ids)-1, sourceStart, sourceEnd)
		if err != nil {
			return err
		}
		predicted := ""
		var span []int
		if len(spans) > 0 {
			span = []int{spans[0][0], spans[0][1]}
			runes := []rune(source)
			if spans[0][0] >= 0 && spans[0][1] < len(runes) {
				predicted = string(runes[spans[0][0] : spans[0][1]+1])
			}
		}
		ok := predicted == c.Answer
		if ok {
			report.Correct++
		}
		report.Results = append(report.Results, pointerCase{
			ID: c.ID, Task: c.Task, Question: c.Question, Source: source,
			Answer: c.Answer, Predicted: predicted, Span: span, Correct: ok,
		})
		report.Total++
	}
	if err := os.MkdirAll(filepath.Dir(*outPath), 0755); err != nil {
		return err
	}
	body, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	if err := os.WriteFile(*outPath, body, 0644); err != nil {
		return err
	}
	fmt.Printf("extract-entity correct=%d/%d report=%s\n", report.Correct, report.Total, *outPath)
	return nil
}
