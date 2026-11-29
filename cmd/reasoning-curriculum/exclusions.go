package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

type exclusions struct {
	Worlds, Groups map[string]bool
	Sources        map[string]string
}

// Identity retains actual entity names, normalizes order, and uses exactly the
// scene.group representation. It does not collapse every isomorphic basic task.
func parseFactText(text, task string) (fact, bool) {
	text = strings.TrimSpace(strings.TrimSuffix(text, "。"))
	if text == "" || strings.ContainsAny(text, "？?") {
		return fact{}, false
	}
	if task == "size" {
		a, b, ok := strings.Cut(strings.TrimSuffix(text, "大"), "比")
		return fact{Kind: "edge", Greater: a, Lesser: b}, ok && a != "" && b != "" && strings.HasSuffix(text, "大")
	}
	for _, op := range []struct{ text, kind string }{{"只能在", "or"}, {"不在", "not"}, {"在", "in"}} {
		a, b, ok := strings.Cut(text, op.text)
		if !ok {
			continue
		}
		if a == "" || b == "" {
			return fact{}, false
		}
		places := strings.Split(b, "或")
		kind := op.kind
		if len(places) > 1 {
			kind = "or"
		}
		return fact{Kind: kind, Person: a, Places: places}, true
	}
	return fact{}, false
}

func projectRoot() (string, error) {
	dir, err := os.Getwd()
	if err != nil {
		return "", err
	}
	for {
		if _, err := os.Stat(filepath.Join(dir, "go.mod")); err == nil {
			return dir, nil
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			return "", fmt.Errorf("run inside project")
		}
		dir = parent
	}
}

func loadExclusions(roots []string) (exclusions, error) {
	out := exclusions{Worlds: map[string]bool{}, Groups: map[string]bool{}, Sources: map[string]string{}}
	project, err := projectRoot()
	if err != nil {
		return out, err
	}
	for _, root := range roots {
		if !filepath.IsAbs(root) {
			root = filepath.Join(project, root)
		}
		err := filepath.WalkDir(root, func(path string, entry fs.DirEntry, walkErr error) error {
			if walkErr != nil {
				return walkErr
			}
			if entry.IsDir() || !strings.HasSuffix(path, ".jsonl") {
				return nil
			}
			raw, err := os.ReadFile(path)
			if err != nil {
				return err
			}
			relative, _ := filepath.Rel(project, path)
			out.Sources[filepath.ToSlash(relative)] = fmt.Sprintf("%x", sha256.Sum256(raw))
			scanner := bufio.NewScanner(bytes.NewReader(raw))
			scanner.Buffer(make([]byte, 4096), 4<<20)
			for scanner.Scan() {
				var row struct {
					Task, Group, Question string
					Facts                 []string
					FactScene             string `json:"fact_scene"`
				}
				if err := json.Unmarshal(scanner.Bytes(), &row); err != nil {
					return err
				}
				if row.Task != "size" && row.Task != "information" {
					continue
				}
				if row.Group != "" {
					out.Groups[row.Group] = true
				}
				if row.FactScene != "" {
					out.Worlds[row.FactScene] = true
				}
				displayed := row.Facts
				if len(displayed) == 0 {
					displayed = strings.Split(row.Question, "。")
				}
				s := scene{task: row.Task}
				for _, text := range displayed {
					if f, ok := parseFactText(text, row.Task); ok {
						s.facts = append(s.facts, f)
					}
				}
				if len(s.facts) > 0 {
					out.Worlds[s.group()] = true
				}
			}
			return scanner.Err()
		})
		if err != nil {
			return out, err
		}
	}
	return out, nil
}
