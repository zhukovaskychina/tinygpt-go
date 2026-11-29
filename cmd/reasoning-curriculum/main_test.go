package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

func TestOpenWorldAndActualProofDepth(t *testing.T) {
	for _, tc := range []struct {
		facts         []fact
		person, place string
		neg           bool
		answer        string
		depth         int
	}{
		{[]fact{{Kind: "not", Person: "甲", Places: []string{"教室"}}}, "甲", "操场", false, "无法确定", 0},
		{[]fact{{Kind: "not", Person: "甲", Places: []string{"教室"}}}, "甲", "教室", false, "否", 1},
		{[]fact{{Kind: "or", Person: "甲", Places: []string{"教室", "操场"}}}, "甲", "教室", false, "无法确定", 0},
		{[]fact{{Kind: "or", Person: "甲", Places: []string{"教室", "操场"}}, {Kind: "not", Person: "甲", Places: []string{"教室"}}}, "甲", "操场", false, "是", 2},
		{[]fact{{Kind: "or", Person: "甲", Places: []string{"教室", "操场", "厨房"}}, {Kind: "not", Person: "甲", Places: []string{"教室"}}, {Kind: "not", Person: "甲", Places: []string{"操场"}}}, "甲", "厨房", true, "否", 3},
	} {
		answer, depth, _, err := judgeInfo(tc.facts, tc.person, tc.place, tc.neg)
		if err != nil || answer != tc.answer || depth != tc.depth {
			t.Fatalf("%+v got %s depth%d %v", tc, answer, depth, err)
		}
	}
	_, _, _, err := judgeInfo([]fact{{Kind: "in", Person: "甲", Places: []string{"厨房"}}, {Kind: "not", Person: "甲", Places: []string{"厨房"}}}, "甲", "厨房", false)
	if err == nil {
		t.Fatal("contradiction accepted")
	}
}

func TestDiagnosticGroupsBalanceAndReproducibility(t *testing.T) {
	first, second := filepath.Join(t.TempDir(), "export"), filepath.Join(t.TempDir(), "export")
	exclusionRoot := t.TempDir()
	vocabulary := string([]rune("小只写答案每个人能在一地方甲乙丙丁戊己庚辛球兔盒生厨房卧室教室花园客厅书房比大吗不是否无法确定或，请问根据已知信息回答判断成立推导。？：；"))
	cp := filepath.Join(t.TempDir(), "vocab.json")
	raw, _ := json.Marshal(map[string]any{"vocabulary": vocabulary})
	if err := os.WriteFile(cp, raw, 0600); err != nil {
		t.Fatal(err)
	}
	for _, out := range []string{first, second} {
		if err := generate(out, cp, 20261127, exclusionRoot); err != nil {
			t.Fatal(err)
		}
	}
	// Compare both complete exports and check each file against its manifest.
	entries, err := os.ReadDir(first)
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 26 {
		t.Fatalf("files=%d", len(entries))
	}
	var manifest struct {
		Files map[string]struct {
			SHA256 string `json:"sha256"`
		}
	}
	manifestBytes, err := os.ReadFile(filepath.Join(first, "manifest.json"))
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(manifestBytes, &manifest); err != nil {
		t.Fatal(err)
	}
	for _, entry := range entries {
		name := entry.Name()
		a, err := os.ReadFile(filepath.Join(first, name))
		if err != nil {
			t.Fatal(err)
		}
		b, err := os.ReadFile(filepath.Join(second, name))
		if err != nil {
			t.Fatal(err)
		}
		if !bytes.Equal(a, b) {
			t.Fatalf("non-reproducible %s", name)
		}
		if strings.HasSuffix(name, ".jsonl") && fmt.Sprintf("%x", sha256.Sum256(a)) != manifest.Files[name].SHA256 {
			t.Fatalf("hash mismatch %s", name)
		}
		if !strings.HasSuffix(name, ".direct.jsonl") {
			continue
		}
		direct, err := readRecords(filepath.Join(first, name))
		if err != nil {
			t.Fatal(err)
		}
		wrapped, err := readRecords(filepath.Join(first, strings.Replace(name, ".direct.jsonl", ".proof.jsonl", 1)))
		if err != nil {
			t.Fatal(err)
		}
		if len(direct) != len(wrapped) {
			t.Fatalf("condition sizes differ %s", name)
		}
		for i, r := range direct {
			if r.ID != wrapped[i].ID || r.Messages[0] != wrapped[i].Messages[0] || wrapped[i].Messages[1].Content != "推导：根据已知信息判断；答案："+r.Answer+"。" {
				t.Fatalf("format/input mismatch %s", name)
			}
		}
	}
	allGroups := map[string]string{}
	worldOwners, inputOwners := map[string]string{}, map[string]string{}
	for _, task := range []string{"size", "information"} {
		parents := map[string]record{}
		for _, split := range []string{"train", "dev", "test"} {
			name := task + "-" + split + ".direct.jsonl"
			rows, err := readRecords(filepath.Join(first, name))
			if err != nil {
				t.Fatal(err)
			}
			t.Run(task+"-"+split, func(t *testing.T) { verifyContrasts(t, task, split, rows) })
			counts := map[string]int{}
			for _, row := range rows {
				if split == "test" {
					parents[row.ID] = row
				}
				counts[row.Answer]++
				if old, exists := worldOwners[row.FactScene]; exists && old != row.Group {
					t.Fatal("semantic fact world reused across cohorts")
				}
				worldOwners[row.FactScene] = row.Group
				if previous, exists := inputOwners[row.Question]; exists {
					t.Fatalf("duplicate base question in %s and %s", previous, split)
				}
				inputOwners[row.Question] = split
				if old, ok := allGroups[row.Group]; ok && old != split {
					t.Fatal("scene crossed splits")
				}
				allGroups[row.Group] = split
				if row.Messages[0].Content != row.Question || row.Messages[1].Content != "答案："+row.Answer+"。" {
					t.Fatal("input/target mismatch")
				}
			}
			if split == "train" && len(rows) != trainCohorts*12 || split == "dev" && len(rows) != devCohorts*12 {
				t.Fatalf("%s rows=%d", name, len(rows))
			}
			if counts["是"] != counts["否"] || counts["是"] != counts["无法确定"] {
				t.Fatalf("%s: %v", name, counts)
			}

		}
		for _, variant := range []string{"reordered", "renamed"} {
			rows, err := readRecords(filepath.Join(first, task+"-test-"+variant+".direct.jsonl"))
			if err != nil {
				t.Fatal(err)
			}
			if len(rows) != len(parents) {
				t.Fatal("paired case count changed")
			}
			for _, row := range rows {
				parent, ok := parents[row.ParentID]
				if row.InputChanged == nil || *row.InputChanged != (row.Question != parent.Question) {
					t.Fatal("wrong changed-input metadata")
				}
				if old := inputOwners[row.Question]; old != "" && old != "test" {
					t.Fatal("paired input appeared in training/development")
				}
				if !ok || parent.Answer != row.Answer || parent.Group != row.Group || row.Split != "test" {
					t.Fatal("paired lineage/truth/split changed")
				}
			}
		}
	}
}

func TestAllKindsTrainingCoverageIsBalancedAndSplit(t *testing.T) {
	out := filepath.Join(t.TempDir(), "all-kinds")
	checkpoint := filepath.Join(t.TempDir(), "vocab.json")
	vocabulary := string([]rune("小只写答案每个人能在一地方甲乙丙丁戊己庚辛球兔盒生厨房卧室教室花园客厅书房比大吗不是否无法确定或，请问根据已知信息回答判断成立推导。？：；"))
	raw, _ := json.Marshal(map[string]any{"vocabulary": vocabulary})
	if err := os.WriteFile(checkpoint, raw, 0600); err != nil {
		t.Fatal(err)
	}
	if err := generateWithConfig(out, checkpoint, 20261128, generationConfig{
		version:    "curriculum-v4-all-kinds-test",
		trainKinds: []int{0, 1, 2, 3}, devKinds: []int{0, 1, 2, 3},
		trainCohortsPerKind: 3, devCohortsPerKind: 2,
		scope: "test full difficulty coverage",
	}, t.TempDir()); err != nil {
		t.Fatal(err)
	}
	for _, split := range []string{"train", "dev"} {
		for _, task := range []string{"size", "information"} {
			rows, err := readRecords(filepath.Join(out, task+"-"+split+".proof.jsonl"))
			if err != nil {
				t.Fatal(err)
			}
			counts := map[string]int{}
			for _, row := range rows {
				counts[row.Difficulty]++
			}
			perKind := 3
			if split == "dev" {
				perKind = 2
			}
			for _, difficulty := range []string{"basic", "two", "three", "variation"} {
				if got, want := counts[difficulty], perKind*12; got != want {
					t.Fatalf("%s %s %s rows=%d want=%d", task, split, difficulty, got, want)
				}
			}
		}
	}
}

func TestInformationAgainstFinitePossibleWorlds(t *testing.T) {
	places := []string{"甲地", "乙地", "丙地", "丁地"}
	for count := 1; count <= len(places); count++ {
		for mask := 0; mask < 1<<count; mask++ {
			facts := []fact{{Kind: "or", Person: "甲", Places: places[:count]}}
			var worlds []string
			for i, place := range places[:count] {
				if mask&(1<<i) != 0 {
					facts = append(facts, fact{Kind: "not", Person: "甲", Places: []string{place}})
				} else {
					worlds = append(worlds, place)
				}
			}
			for _, query := range append(append([]string{}, places...), "外地") {
				for _, negated := range []bool{false, true} {
					got, _, _, err := judgeInfo(facts, "甲", query, negated)
					if len(worlds) == 0 {
						if err == nil {
							t.Fatal("empty possible-world set accepted")
						}
						continue
					}
					if err != nil {
						t.Fatal(err)
					}
					trueCount := 0
					for _, world := range worlds {
						truth := world == query
						if negated {
							truth = !truth
						}
						if truth {
							trueCount++
						}
					}
					want := "无法确定"
					if trueCount == len(worlds) {
						want = "是"
					} else if trueCount == 0 {
						want = "否"
					}
					if got != want {
						t.Fatalf("worlds=%v q=%s neg=%v: got%s want%s", worlds, query, negated, got, want)
					}
				}
			}
		}
	}
}

func TestSemanticSceneIdentityAndUnknownDistractors(t *testing.T) {
	a := scene{task: "information", facts: []fact{{Kind: "or", Person: "甲", Places: []string{"厨房", "教室"}}, {Kind: "not", Person: "乙", Places: []string{"卧室"}}}}
	b := scene{task: "information", facts: []fact{{Kind: "not", Person: "乙", Places: []string{"卧室"}}, {Kind: "or", Person: "甲", Places: []string{"教室", "厨房"}}}}
	if a.group() != b.group() {
		t.Fatal("disjunction/fact reordering changed scene group")
	}
	if a.distractors("甲", "厨房") != 1 {
		t.Fatal("unknown evidence counted as a distractor")
	}
}

func verifyContrasts(t *testing.T, task, split string, rows []record) {
	t.Helper()
	type labels map[string]int
	roleCounts := map[string]labels{}
	matched := map[string]map[string]bool{}
	families := map[string]int{}
	depths := map[string]int{}
	positionGold := map[string]bool{}
	groups := map[string]bool{}
	seen := map[string]bool{}
	for _, r := range rows {
		if seen[r.Question] {
			t.Fatal("duplicate exact acceptance input")
		}
		seen[r.Question] = true
		groups[r.Group] = true
		families[r.Difficulty]++
		if (r.Difficulty == "two" && r.ProofDepth == 2) || (r.Difficulty == "three" && r.ProofDepth == 3) {
			depths[r.Difficulty]++
		}
		key := r.Group + "/" + r.QueryA + "/" + r.QueryB
		if r.Negated {
			key += "/neg"
		}
		if task == "size" {
			role := func(e string) string {
				a, b := false, false
				for _, f := range r.Facts {
					left, right, _ := strings.Cut(strings.TrimSuffix(f, "大。"), "比")
					a = a || left == e
					b = b || right == e
				}
				if a && b {
					return "i"
				}
				if a {
					return "s"
				}
				return "t"
			}
			sig := role(r.QueryA) + role(r.QueryB)
			if roleCounts[sig] == nil {
				roleCounts[sig] = labels{}
			}
			roleCounts[sig][r.Answer]++
			key += "/" + sig
		} else {
			for _, f := range r.Facts {
				rest, ok := strings.CutPrefix(f, r.QueryA+"只能在")
				if !ok {
					continue
				}
				list := strings.Split(strings.TrimSuffix(rest, "。"), "或")
				key += "/" + strings.Join(list, "|")
				if r.ProofDepth >= 2 {
					i := slices.Index(list, r.QueryB)
					if i < 0 {
						t.Fatal("invalid deep query")
					}
					positionGold[fmt.Sprintf("%d/%d/%s", len(list), i, r.Answer)] = true
				}
			}
		}
		if matched[key] == nil {
			matched[key] = map[string]bool{}
		}
		matched[key][r.Answer] = true
	}
	changed := 0
	for _, labels := range matched {
		if len(labels) > 1 {
			changed++
		}
	}
	if changed == 0 {
		t.Error("no same-query same-signature counterfactual siblings with opposing truths")
	}
	if task == "size" {
		score := 0
		for _, counts := range roleCounts {
			best := 0
			for _, count := range counts {
				best = max(best, count)
			}
			score += best
		}
		if 3*score > 2*len(rows) {
			t.Errorf("endpoint-only %d/%d", score, len(rows))
		}
		for _, gold := range []string{"是", "否", "无法确定"} {
			if roleCounts["ii"][gold] == 0 {
				t.Errorf("missing interior pair gold %s", gold)
			}
		}
		for _, role := range []string{"st", "ts"} {
			if roleCounts[role]["无法确定"] == 0 {
				t.Errorf("no disconnected %s", role)
			}
		}
	}
	if split != "test" {
		want := trainCohorts
		if split == "dev" {
			want = devCohorts
		}
		if len(groups) != want {
			t.Errorf("cohorts=%d", len(groups))
		}
		return
	}
	for _, group := range []string{"basic", "variation"} {
		if families[group] < 100 {
			t.Errorf("family %s total=%d", group, families[group])
		}
	}
	for _, group := range []string{"two", "three"} {
		if depths[group] < 100 {
			t.Errorf("genuine %s count %d", group, depths[group])
		}
	}
	if task == "information" {
		for _, n := range []int{2, 3} {
			for i := 0; i < n; i++ {
				for _, gold := range []string{"是", "否"} {
					if !positionGold[fmt.Sprintf("%d/%d/%s", n, i, gold)] {
						t.Errorf("missing survivor length=%d pos=%d gold=%s", n, i, gold)
					}
				}
			}
		}
	}
}
