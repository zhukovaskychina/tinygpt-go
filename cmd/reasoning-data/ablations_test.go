package main

import (
	"strings"
	"testing"
	r "tinygpt/internal/reasoning"
)

func TestPairedAblationsPreserveLogic(t *testing.T) {
	base := sample{ID: "hand", Task: "size", Difficulty: "variation", Group: "size/红球>蓝球,蓝球>黄球,黄球>白球", Template: 4, Answer: "是", Trace: "红球大于蓝球，蓝球大于黄球，黄球大于白球，红球大于白球", Question: "小甲在厨房。红球比蓝球大。蓝球比黄球大。黄球比白球大。黑球比绿球大。只看前面的话，请判断：根据这些信息，红球比白球大吗？"}
	sets, err := ablations([]sample{base})
	if err != nil {
		t.Fatal(err)
	}
	noNoise := sets["ablation-no-noise.jsonl"][0]
	if strings.Contains(noNoise.Question, "小甲在厨房") || strings.Contains(noNoise.Question, "黑球比绿球大") || !strings.Contains(noNoise.Question, "蓝球比黄球大") {
		t.Fatal("removed relevant facts or retained noise")
	}
	words := sets["ablation-seen-words.jsonl"][0]
	if words.Template != 0 || strings.Contains(words.Question, "请判断") || !strings.HasSuffix(words.Question, "红球比白球大吗？") {
		t.Fatal("query family intervention failed")
	}
	renamed := sets["ablation-renamed.jsonl"][0]
	if renamed.Group == base.Group || split(renamed.Group) != "test" {
		t.Fatal("renaming leaked into training scene groups")
	}
	var edges []r.Edge
	for _, e := range strings.Split(strings.TrimPrefix(renamed.Group, "size/"), ",") {
		ends := strings.Split(e, ">")
		edges = append(edges, r.Edge{Greater: ends[0], Lesser: ends[1]})
	}
	q := []rune(renamed.Question)
	q = q[len(q)-8:]
	a, b := string(q[:2]), string(q[3:5])
	answer, err := r.Compare(edges, a, b)
	if err != nil || answer != renamed.Answer {
		t.Fatalf("renaming changed logic: %s %s %v", answer, renamed.Answer, err)
	}
}
