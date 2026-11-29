package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
)

// 这是离线评估，不被 Reply 调用，也不改变模型回答。
type EvalCase struct {
	ID       string    `json:"id"`
	Category string    `json:"category"`
	Question string    `json:"question"`
	History  []Message `json:"history,omitempty"`
	Match    string    `json:"match"`
	Forbid   string    `json:"forbid,omitempty"`
	Seen     bool      `json:"seen"`
}
type EvalResult struct {
	Case         EvalCase `json:"case"`
	Answer       string   `json:"answer"`
	Passed       bool     `json:"passed"`
	UnknownChars string   `json:"unknown_chars,omitempty"`
	Error        string   `json:"error,omitempty"`
}
type EvalScore struct {
	Passed int `json:"passed"`
	Total  int `json:"total"`
}

func evalChatCommand(args []string) error {
	fs := flag.NewFlagSet("eval-chat", flag.ContinueOnError)
	file := fs.String("model", defaultChatCheckpoint, "checkpoint")
	personaFile := fs.String("persona", "data/persona/rabbit.json", "persona")
	casesFile := fs.String("cases", "data/persona/dev.jsonl", "evaluation-only JSONL")
	out := fs.String("out", "out/rabbit-eval.json", "report")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 {
		return fmt.Errorf("eval-chat accepts flags only")
	}
	p, err := loadPersona(*personaFile)
	if err != nil {
		return err
	}
	m, tok, err := LoadCheckpoint(*file)
	if err != nil {
		return err
	}
	cases, err := readJSONL[EvalCase](*casesFile)
	if err != nil {
		return err
	}
	scores := map[string]EvalScore{}
	byExposure := map[string]map[string]EvalScore{"seen": {}, "unseen": {}}
	results := make([]EvalResult, 0, len(cases))
	for _, c := range cases {
		match, err := regexp.Compile(c.Match)
		if err != nil {
			return err
		}
		var forbid *regexp.Regexp
		if c.Forbid != "" {
			forbid, err = regexp.Compile(c.Forbid)
			if err != nil {
				return err
			}
		}
		r := EvalResult{Case: c}
		unknown := map[rune]bool{}
		for _, ch := range c.Question {
			if _, ok := tok.ids[ch]; !ok {
				unknown[ch] = true
			}
		}
		chars := make([]rune, 0, len(unknown))
		for ch := range unknown {
			chars = append(chars, ch)
		}
		sort.Slice(chars, func(i, j int) bool { return chars[i] < chars[j] })
		r.UnknownChars = string(chars)
		r.Answer, err = Reply(m, tok, p, c.History, c.Question, 96, .15, 42)
		if err != nil {
			r.Error = err.Error()
		} else {
			r.Passed = match.MatchString(r.Answer) && (forbid == nil || !forbid.MatchString(r.Answer))
		}
		s := scores[c.Category]
		s.Total++
		if r.Passed {
			s.Passed++
		}
		scores[c.Category] = s
		exposure := "unseen"
		if c.Seen {
			exposure = "seen"
		}
		e := byExposure[exposure][c.Category]
		e.Total++
		if r.Passed {
			e.Passed++
		}
		byExposure[exposure][c.Category] = e
		results = append(results, r)
		status := "FAIL"
		if r.Passed {
			status = "PASS"
		}
		fmt.Printf("%s %s question=%s answer=%s unknown=%s\n", status, c.ID, c.Question, r.Answer, r.UnknownChars)
	}
	report := struct {
		Model      string                          `json:"model"`
		Scores     map[string]EvalScore            `json:"scores"`
		Results    []EvalResult                    `json:"results"`
		ByExposure map[string]map[string]EvalScore `json:"by_exposure"`
	}{*file, scores, results, byExposure}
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
	keys := make([]string, 0, len(scores))
	for k := range scores {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, k := range keys {
		s := scores[k]
		fmt.Printf("%s=%d/%d\n", k, s.Passed, s.Total)
	}
	fmt.Printf("report=%s\n", *out)
	return nil
}
