package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestOldDerivedWorldExclusion(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "old.jsonl")
	if err := os.WriteFile(path, []byte(`{"task":"information","group":"old-root","fact_scene":"source-id","facts":["乙生只能在教室或厨房。","甲生不在卧室。"]}`+"\n"), 0600); err != nil {
		t.Fatal(err)
	}
	got, err := loadExclusions([]string{root})
	if err != nil {
		t.Fatal(err)
	}
	s := scene{task: "information", facts: []fact{{Kind: "not", Person: "甲生", Places: []string{"卧室"}}, {Kind: "or", Person: "乙生", Places: []string{"厨房", "教室"}}}}
	if !got.Worlds[s.group()] || !got.Worlds["source-id"] || !got.Groups["old-root"] || len(got.Sources) != 1 {
		t.Fatalf("missing exclusions: %+v", got)
	}
	s.facts[0].Person = "丙生"
	if got.Worlds[s.group()] {
		t.Fatal("collapsed all entity renamings")
	}
}
