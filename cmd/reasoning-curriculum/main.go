// Offline controlled diagnostics. Never imported by the runtime model/server.
package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"math/rand"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	r "tinygpt/internal/reasoning"
	"unicode/utf8"
)

const version = "curriculum-v3-basic-coverage"

const trainCohorts = 64
const devCohorts = 32

type generationConfig struct {
	version              string
	trainKinds, devKinds []int
	trainCohortsPerKind  int
	devCohortsPerKind    int
	scope                string
}

func defaultGenerationConfig() generationConfig {
	return generationConfig{
		version: version, trainKinds: []int{0}, devKinds: []int{0},
		trainCohortsPerKind: trainCohorts, devCohortsPerKind: devCohorts,
		scope: "first contrast only basic grammar and 8 versus 64 independent cohorts; no loss/architecture/prefix augmentation change",
	}
}

func allKindsGenerationConfig(trainPerKind, devPerKind int) generationConfig {
	return generationConfig{
		version:    "curriculum-v4-all-kinds",
		trainKinds: []int{0, 1, 2, 3}, devKinds: []int{0, 1, 2, 3},
		trainCohortsPerKind: trainPerKind, devCohortsPerKind: devPerKind,
		scope: "single coverage intervention: include basic, two-step, three-step, and variation groups in train and dev; preserve v3 grammar and test quotas",
	}
}

var locations = []string{"厨房", "卧室", "教室", "花园", "客厅", "书房"}
var names = []string{"甲", "乙", "丙", "丁", "戊", "己", "庚", "辛"}

type fact struct {
	Kind, Person    string
	Places          []string
	Greater, Lesser string
}

func (f fact) text() string {
	switch f.Kind {
	case "edge":
		return f.Greater + "比" + f.Lesser + "大。"
	case "in":
		return f.Person + "在" + f.Places[0] + "。"
	case "not":
		return f.Person + "不在" + f.Places[0] + "。"
	case "or":
		return f.Person + "只能在" + strings.Join(f.Places, "或") + "。"
	}
	panic("unknown fact kind")
}

// The domain has one current place per person, stated in every information
// prompt. Negative evidence alone never identifies any other place.
func judgeInfo(facts []fact, person, place string, negated bool) (string, int, []string, error) {
	people := map[string]bool{}
	for _, f := range facts {
		people[f.Person] = true
	}
	for p := range people {
		known := ""
		negative := map[string]bool{}
		var possible []string
		for _, f := range facts {
			if f.Person != p {
				continue
			}
			switch f.Kind {
			case "in":
				if known != "" && known != f.Places[0] {
					return "", 0, nil, fmt.Errorf("conflicting locations")
				}
				known = f.Places[0]
			case "not":
				negative[f.Places[0]] = true
			case "or":
				if possible != nil {
					return "", 0, nil, fmt.Errorf("multiple candidate clauses")
				}
				possible = f.Places
			}
		}
		if known != "" && negative[known] {
			return "", 0, nil, fmt.Errorf("positive/negative conflict")
		}
		if possible != nil {
			left := 0
			knownAllowed := known == ""
			for _, x := range possible {
				if !negative[x] {
					left++
				}
				if x == known {
					knownAllowed = true
				}
			}
			if left == 0 || !knownAllowed {
				return "", 0, nil, fmt.Errorf("inconsistent exhaustive candidates")
			}
		}
	}
	known := ""
	negative := map[string]int{}
	var possible []string
	candidateIndex := -1
	knownIndex := -1
	for i, f := range facts {
		if f.Person != person {
			continue
		}
		switch f.Kind {
		case "in":
			known = f.Places[0]
			knownIndex = i
		case "not":
			negative[f.Places[0]] = i
		case "or":
			possible = f.Places
			candidateIndex = i
		}
	}
	answer, depth := "无法确定", 0
	support := []string{}
	ref := func(i int) string { return fmt.Sprintf("f%d", i+1) }
	if i, ok := negative[place]; ok {
		answer, depth = "否", 1
		support = []string{ref(i)}
	} else if known != "" {
		answer, depth = "否", 2
		if known == place {
			answer, depth = "是", 1
		}
		support = []string{ref(knownIndex)}
	} else if possible != nil {
		contains := false
		var remaining []string
		support = []string{ref(candidateIndex)}
		for _, p := range possible {
			if p == place {
				contains = true
			}
			if i, excluded := negative[p]; excluded {
				support = append(support, ref(i))
			} else {
				remaining = append(remaining, p)
			}
		}
		if !contains {
			answer, depth = "否", 1
			support = support[:1]
		} else if len(remaining) == 1 {
			answer, depth = "是", len(possible)
		} else {
			support = nil
		}
	}
	if negated {
		if answer == "是" {
			answer = "否"
		} else if answer == "否" {
			answer = "是"
		}
	}
	return answer, depth, support, nil
}

func judgeSize(facts []fact, a, b string) (string, int, []string, error) {
	var edges []r.Edge
	for _, f := range facts {
		edges = append(edges, r.Edge{Greater: f.Greater, Lesser: f.Lesser})
	}
	answer, err := r.Compare(edges, a, b)
	if err != nil {
		return "", 0, nil, err
	}
	if answer == r.Unknown {
		return answer, 0, nil, nil
	}
	if answer == "否" {
		a, b = b, a
	}
	type node struct {
		v    string
		path []string
	}
	queue := []node{{v: a}}
	seen := map[string]bool{a: true}
	for len(queue) > 0 {
		current := queue[0]
		queue = queue[1:]
		for i, f := range facts {
			if f.Greater != current.v || seen[f.Lesser] {
				continue
			}
			path := append(append([]string{}, current.path...), fmt.Sprintf("f%d", i+1))
			if f.Lesser == b {
				return answer, len(path), path, nil
			}
			seen[f.Lesser] = true
			queue = append(queue, node{f.Lesser, path})
		}
	}
	return "", 0, nil, fmt.Errorf("comparison proof absent")
}

type message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}
type record struct {
	ID              string    `json:"id"`
	Category        string    `json:"category"`
	Messages        []message `json:"messages"`
	Task            string    `json:"task"`
	Difficulty      string    `json:"difficulty"`
	Question        string    `json:"question"`
	Answer          string    `json:"answer"`
	Group           string    `json:"group"`
	SceneGroup      string    `json:"scene_group"`
	Source          string    `json:"source"`
	SourceVersion   string    `json:"source_version"`
	License         string    `json:"license"`
	Facts           []string  `json:"facts"`
	Rules           []string  `json:"rules"`
	Support         []string  `json:"support"`
	ProofDepth      int       `json:"proof_depth"`
	DistractorCount int       `json:"distractor_count"`
	Template        int       `json:"template"`
	TemplateFamily  string    `json:"template_family"`
	Split           string    `json:"split"`
	QueryA          string    `json:"query_a"`
	QueryB          string    `json:"query_b"`
	Negated         bool      `json:"query_negated"`
	ParentID        string    `json:"parent_id,omitempty"`
	Variant         string    `json:"variant,omitempty"`
	FactScene       string    `json:"fact_scene"`
	InputChanged    *bool     `json:"input_changed,omitempty"`
}
type scene struct {
	task    string
	facts   []fact
	queries [][3]string
	family  int
}

// Each cohort holds two fact worlds. Mutate evidence before assigning any
// split. Sorted fact-world identities make the split invariant to sibling,
// fact and disjunction display order.
type cohort [2]scene

func (c cohort) group() string {
	worlds := []string{c[0].group(), c[1].group()}
	sort.Strings(worlds)
	sum := sha256.Sum256([]byte(strings.Join(worlds, "\n")))
	return fmt.Sprintf("%s/cohort-%x", c[0].task, sum)
}

func makeCohort(rng *rand.Rand, task string, kind int, interior bool) cohort {
	family := 0
	if kind == 3 {
		family = 1
		kind = rng.Intn(3)
	}
	var worlds cohort
	if task == "size" {
		worlds = sizeWorlds(rng, kind+1, interior)
	} else {
		worlds = informationWorlds(rng, kind)
	}
	// Use one random display permutation for both siblings: only the evidence
	// needs to change. Across cohorts there is no fixed ordering of facts.
	order := rng.Perm(len(worlds[0].facts))
	for i := range worlds {
		worlds[i].task, worlds[i].family = task, family
		facts := make([]fact, len(order))
		for j, k := range order {
			facts[j] = worlds[i].facts[k]
		}
		worlds[i].facts = facts
	}
	return worlds
}

func sizeWorlds(rng *rand.Rand, depth int, interior bool) cohort {
	// Use two equally long disconnected chains. Swap both suffixes to change
	// reachability while preserving every entity's source/interior/sink role.
	length := depth + 1
	start := 0
	if interior {
		length += 2
		start = 1
	}
	inventory := append([]string{}, names...)
	for _, name := range names {
		inventory = append(inventory, "小"+name)
	}
	rng.Shuffle(len(inventory), func(i, j int) { inventory[i], inventory[j] = inventory[j], inventory[i] })
	entity := func(chain, pos int) string { return inventory[chain*length+pos] + "球" }
	var worlds cohort
	for sibling := range worlds {
		for chain := 0; chain < 2; chain++ {
			at := func(pos int) string {
				branch := chain
				if pos >= start+depth {
					branch ^= sibling
				}
				return entity(branch, pos)
			}
			for i := 1; i < length; i++ {
				worlds[sibling].facts = append(worlds[sibling].facts, fact{Kind: "edge", Greater: at(i - 1), Lesser: at(i)})
			}
		}
		a, b := entity(0, start), entity(sibling, start+depth)
		c, d := entity(1, start), entity(1^sibling, start+depth)
		worlds[sibling].queries = [][3]string{{a, b, ""}, {b, a, ""}, {c, d, ""}, {d, c, ""}, {a, d, ""}, {d, a, ""}}
	}
	return worlds
}

func informationWorlds(rng *rand.Rand, kind int) cohort {
	n, p := rng.Perm(len(names)), rng.Perm(len(locations))
	person := func(i int) string { return names[n[i]] + "兔" }
	place := func(i int) string { return locations[p[i]] }
	var worlds cohort
	unknownPerson, unknownPlace := person(1), place(4)
	if kind == 0 {
		if rng.Intn(2) == 0 {
			unknownPerson, unknownPlace = person(2), place(2)
		}
		for i := range worlds {
			worlds[i].facts = []fact{
				{Kind: "in", Person: person(0), Places: []string{place(i)}},
				{Kind: "not", Person: person(1), Places: []string{place(5)}},
				{Kind: "or", Person: person(2), Places: []string{place(2), place(3)}},
			}
			worlds[i].queries = polarQueries([2]string{person(0), place(0)}, [2]string{person(1), place(5)}, [2]string{unknownPerson, unknownPlace})
		}
		return worlds
	}
	count := kind + 1
	choices := make([]string, count)
	for i := range choices {
		choices[i] = place(i)
	}
	// Draw two distinct survivors independently of candidate display order;
	// ask about BOTH in both worlds with both question polarities.
	survivors := rng.Perm(count)[:2]
	for i, kept := range survivors {
		facts := []fact{{Kind: "or", Person: person(0), Places: choices}}
		for j, choice := range choices {
			if j != kept {
				facts = append(facts, fact{Kind: "not", Person: person(0), Places: []string{choice}})
			}
		}
		facts = append(facts, fact{Kind: "not", Person: person(1), Places: []string{place(5)}}, fact{Kind: "in", Person: person(2), Places: []string{place(3)}})
		worlds[i].facts = facts
		worlds[i].queries = polarQueries([2]string{person(0), choices[survivors[0]]}, [2]string{person(0), choices[survivors[1]]}, [2]string{unknownPerson, unknownPlace})
	}
	return worlds
}

func polarQueries(pairs ...[2]string) [][3]string {
	var queries [][3]string
	for _, pair := range pairs {
		queries = append(queries, [3]string{pair[0], pair[1], ""}, [3]string{pair[0], pair[1], "not"})
	}
	return queries
}

func (s scene) group() string {
	parts := []string{}
	for _, f := range s.facts {
		if f.Kind == "or" {
			f.Places = append([]string{}, f.Places...)
			sort.Strings(f.Places)
		}
		parts = append(parts, f.text())
	}
	sort.Strings(parts)
	sum := sha256.Sum256([]byte(s.task + "/" + strings.Join(parts, "")))
	return s.task + "/" + fmt.Sprintf("%x", sum)
}

func (s scene) relevant(a, b string) []fact {
	if s.task == "information" {
		selected := []fact{}
		for _, f := range s.facts {
			if f.Person == a {
				selected = append(selected, f)
			}
		}
		return selected
	}
	related := map[string]bool{a: true, b: true}
	for changed := true; changed; {
		changed = false
		for _, f := range s.facts {
			if related[f.Greater] || related[f.Lesser] {
				if !related[f.Greater] || !related[f.Lesser] {
					changed = true
				}
				related[f.Greater] = true
				related[f.Lesser] = true
			}
		}
	}
	selected := []fact{}
	for _, f := range s.facts {
		if related[f.Greater] || related[f.Lesser] {
			selected = append(selected, f)
		}
	}
	return selected
}

func (s scene) distractors(a, b string) int { return len(s.facts) - len(s.relevant(a, b)) }

func derive(source scene, original record, variant string) (record, error) {
	copyScene := source
	copyScene.facts = append([]fact{}, source.facts...)
	negative := ""
	if original.Negated {
		negative = "not"
	}
	copyScene.queries = [][3]string{{original.QueryA, original.QueryB, negative}}
	switch variant {
	case "reordered":
		for i, j := 0, len(copyScene.facts)-1; i < j; i, j = i+1, j-1 {
			copyScene.facts[i], copyScene.facts[j] = copyScene.facts[j], copyScene.facts[i]
		}
	case "no-noise":
		copyScene.facts = source.relevant(original.QueryA, original.QueryB)
	case "renamed":
		pairs := []string{}
		for _, name := range names {
			pairs = append(pairs, name+"球", name+"盒", name+"兔", name+"生")
		}
		for i, place := range locations {
			pairs = append(pairs, place, locations[(i+1)%len(locations)])
		}
		replacer := strings.NewReplacer(pairs...)
		for i, f := range copyScene.facts {
			f.Person = replacer.Replace(f.Person)
			f.Greater = replacer.Replace(f.Greater)
			f.Lesser = replacer.Replace(f.Lesser)
			f.Places = append([]string{}, f.Places...)
			for j, p := range f.Places {
				f.Places[j] = replacer.Replace(p)
			}
			copyScene.facts[i] = f
		}
		copyScene.queries[0][0] = replacer.Replace(original.QueryA)
		copyScene.queries[0][1] = replacer.Replace(original.QueryB)
	default:
		return record{}, fmt.Errorf("unknown paired variation %q", variant)
	}
	rows, err := copyScene.rows(original.Split, original.Difficulty)
	if err != nil {
		return record{}, err
	}
	row := rows[0]
	if row.Answer != original.Answer {
		return record{}, fmt.Errorf("paired transform changed truth")
	}
	row.ID = original.ID + "-" + variant
	row.ParentID = original.ID
	row.Variant = variant
	changed := row.Question != original.Question
	row.InputChanged = &changed
	row.Group = original.Group
	row.SceneGroup = original.SceneGroup
	return row, nil
}
func splitFor(group string) string {
	h := sha256.Sum256([]byte(group))
	if h[0]%10 == 8 {
		return "dev"
	}
	if h[0]%10 == 9 {
		return "test"
	}
	return "train"
}
func (s scene) rows(split, difficulty string) ([]record, error) {
	group := s.group()
	facts := []string{}
	for _, f := range s.facts {
		facts = append(facts, f.text())
	}
	rows := []record{}
	for i, q := range s.queries {
		var answer string
		var depth int
		var support []string
		var err error
		neg := q[2] == "not"
		query := ""
		if s.task == "size" {
			answer, depth, support, err = judgeSize(s.facts, q[0], q[1])
			query = q[0] + "比" + q[1] + "大吗？"
		} else {
			answer, depth, support, err = judgeInfo(s.facts, q[0], q[1], neg)
			if neg {
				query = q[0] + "不在" + q[1] + "吗？"
			} else {
				query = q[0] + "在" + q[1] + "吗？"
			}
		}
		if err != nil {
			return nil, err
		}
		if s.family == 1 {
			query = "请问，" + query
		}
		prefix := "请根据已知信息回答。"
		rules := []string{}
		if s.task == "information" {
			rules = []string{"每个人只能在一个地方。"}
			prefix += rules[0]
		}
		question := prefix + strings.Join(facts, "") + query
		rows = append(rows, record{ID: fmt.Sprintf("%s-%s-q%d", split, strings.ReplaceAll(group, "/", "-"), i+1), Category: s.task, Messages: []message{{"user", question}, {"assistant", "答案：" + answer + "。"}}, Task: s.task, Difficulty: difficulty, Question: question, Answer: answer, FactScene: group, Group: group, SceneGroup: group, Source: "original-synthetic", SourceVersion: version, License: "project-original; no external text copied", Facts: facts, Rules: rules, Support: support, ProofDepth: depth, DistractorCount: s.distractors(q[0], q[1]), Template: s.family, TemplateFamily: fmt.Sprintf("question-%d", s.family), Split: split, QueryA: q[0], QueryB: q[1], Negated: neg})
	}
	return rows, nil
}

func readRecords(path string) ([]record, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	scanner := bufio.NewScanner(file)
	scanner.Buffer(make([]byte, 4096), 1<<20)
	var rows []record
	for scanner.Scan() {
		var row record
		if err := json.Unmarshal(scanner.Bytes(), &row); err != nil {
			return nil, err
		}
		rows = append(rows, row)
	}
	return rows, scanner.Err()
}
func writeRows(path string, rows []record, format string) error {
	file, err := os.Create(path)
	if err != nil {
		return err
	}
	enc := json.NewEncoder(file)
	enc.SetEscapeHTML(false)
	for _, row := range rows {
		if format == "proof" {
			row.Messages = append([]message{}, row.Messages...)
			row.Messages[1].Content = "推导：根据已知信息判断；答案：" + row.Answer + "。"
		}
		if err := enc.Encode(row); err != nil {
			file.Close()
			return err
		}
	}
	return file.Close()
}

func generate(out, checkpoint string, seed int64, roots ...string) error {
	return generateWithConfig(out, checkpoint, seed, defaultGenerationConfig(), roots...)
}

func generateWithConfig(out, checkpoint string, seed int64, cfg generationConfig, roots ...string) error {
	if len(cfg.trainKinds) == 0 || len(cfg.devKinds) == 0 || cfg.trainCohortsPerKind <= 0 || cfg.devCohortsPerKind <= 0 {
		return fmt.Errorf("invalid generation coverage configuration")
	}
	if _, err := os.Stat(out); err == nil {
		return fmt.Errorf("preserving existing export %s", out)
	} else if !os.IsNotExist(err) {
		return err
	}
	if len(roots) == 0 {
		roots = []string{"data/reasoning", "data/reasoning-expansion/v2", "data/reasoning-expansion/probes-v3"}
	}
	excluded, err := loadExclusions(roots)
	if err != nil {
		return err
	}
	raw, err := os.ReadFile(checkpoint)
	if err != nil {
		return err
	}
	var cp struct {
		Vocabulary   string `json:"vocabulary"`
		ByteFallback bool   `json:"byte_fallback"`
	}
	if err := json.Unmarshal(raw, &cp); err != nil {
		return err
	}
	if !utf8.ValidString(cp.Vocabulary) || cp.Vocabulary == "" {
		return fmt.Errorf("invalid declared vocabulary")
	}
	vocabulary := map[rune]bool{}
	for _, ch := range cp.Vocabulary {
		vocabulary[ch] = true
	}
	check := func(text string) error {
		for _, ch := range text {
			if !vocabulary[ch] && !cp.ByteFallback {
				return fmt.Errorf("undeclared character %q", ch)
			}
		}
		return nil
	}
	// This inventory is declared in code before any split is sampled.
	if err := check("请根据已知信息回答。每个人只能在一个地方。请问，推导：根据已知信息判断；答案：是否无法确定？比大不或吗" + strings.Join(names, "") + "小球兔盒生" + strings.Join(locations, "")); err != nil {
		return err
	}
	if err := os.MkdirAll(out, 0755); err != nil {
		return err
	}
	sealedSizes := map[string]int{}
	manifest := map[string]any{
		"version": cfg.version, "seed": seed, "vocabulary_source": checkpoint,
		"checkpoint_sha256":         fmt.Sprintf("%x", sha256.Sum256(raw)),
		"fixed_vocab_sha256":        fmt.Sprintf("%x", sha256.Sum256([]byte(cp.Vocabulary))),
		"ordinary_vocab_characters": utf8.RuneCountInString(cp.Vocabulary),
		"group_rule":                "SHA256 of sorted sibling fact-world hashes; normalized facts and disjuncts; globally disjoint actual worlds; all query/variation rows inherit cohort split",
		"diagnostic_train_per_task": cfg.trainCohortsPerKind * len(cfg.trainKinds) * 12,
		"diagnostic_dev_per_task":   cfg.devCohortsPerKind * len(cfg.devKinds) * 12, "sealed_per_task": sealedSizes,
		"small_train_cohorts": 8, "old_world_exclusions": excluded.Worlds, "excluded_sources_sha256": excluded.Sources,
		"scope":        cfg.scope,
		"proof_format": "neutral wrapper control; not a valid proof",
		"sealed_quota": "at least 100 unique inputs per basic/variation family and at least 100 depth-2 in two, 100 depth-3 in three per task",
		"proof_depth":  "size: shortest directed path; information: direct evidence=1, single-place exclusion of other than known place=2, exhaustive clause plus exclusions=number of candidates; no proof/unknown=0; added distractors do not add depth",
		"files":        map[string]any{},
	}
	files := manifest["files"].(map[string]any)
	_, sourceFile, _, ok := runtime.Caller(0)
	if !ok {
		return fmt.Errorf("cannot locate generator source for provenance")
	}
	sourceHashes := map[string]string{}
	for _, path := range []string{sourceFile, filepath.Join(filepath.Dir(sourceFile), "audit.go"), filepath.Join(filepath.Dir(sourceFile), "exclusions.go"), filepath.Join(filepath.Dir(sourceFile), "..", "..", "internal", "reasoning", "tasks.go")} {
		data, err := os.ReadFile(path)
		if err != nil {
			return fmt.Errorf("read provenance source: %w", err)
		}
		sourceHashes[filepath.Base(path)] = fmt.Sprintf("%x", sha256.Sum256(data))
	}
	manifest["generator_source_sha256"] = sourceHashes
	audits := map[string]any{}
	manifest["audits"] = audits
	for taskIndex, task := range []string{"size", "information"} {
		usedWorlds := map[string]bool{}
		for world := range excluded.Worlds {
			usedWorlds[world] = true
		}
		usedInputs := map[string]string{}
		for _, split := range []string{"train", "dev", "test"} {
			var rows []record
			sceneByID := map[string]scene{}
			kinds := cfg.trainKinds
			if split == "dev" {
				kinds = cfg.devKinds
			}
			if split == "test" {
				kinds = []int{0, 1, 2, 3}
			}
			for _, kind := range kinds {
				difficulty := []string{"basic", "two", "three", "variation"}[kind]
				target := cfg.trainCohortsPerKind
				if split == "dev" {
					target = cfg.devCohortsPerKind
				}
				if split == "test" {
					target = 9 // 108 basic/variation rows
					if kind == 1 || kind == 2 {
						target = 13 // eight genuinely deep size questions per cohort
						if task == "information" {
							target = 25 // four genuine elimination questions per cohort
						}
					}
				}
				rng := rand.New(rand.NewSource(seed + int64(taskIndex*100001+kind*1009)))
				selected := 0
				for attempts := 0; selected < target; attempts++ {
					if attempts > 1000000 {
						return fmt.Errorf("could not fill %s %s %s", task, split, difficulty)
					}
					worlds := makeCohort(rng, task, kind, selected%4 != 0)
					group := worlds.group()
					if splitFor(group) != split || excluded.Groups[group] {
						continue
					}
					w0, w1 := worlds[0].group(), worlds[1].group()
					if w0 == w1 || usedWorlds[w0] || usedWorlds[w1] {
						continue
					}
					var renamedWorlds []string
					if split == "test" {
						for _, world := range worlds {
							sourceRows, e := world.rows(split, difficulty)
							if e != nil {
								return e
							}
							rename, e := derive(world, sourceRows[0], "renamed")
							if e != nil {
								return e
							}
							renamedWorlds = append(renamedWorlds, rename.FactScene)
						}
						if usedWorlds[renamedWorlds[0]] || usedWorlds[renamedWorlds[1]] {
							continue
						}
					}
					usedWorlds[w0], usedWorlds[w1] = true, true
					for _, world := range renamedWorlds {
						usedWorlds[world] = true
					}
					for _, world := range worlds {
						part, err := world.rows(split, difficulty)
						if err != nil {
							return err
						}
						for _, row := range part {
							if err := check(row.Question + row.Messages[1].Content); err != nil {
								return err
							}
							if old, exists := usedInputs[row.Question]; exists {
								return fmt.Errorf("duplicate base input in %s and %s", old, split)
							}
							usedInputs[row.Question] = split
							row.Group, row.SceneGroup = group, group
							sceneByID[row.ID] = world
							rows = append(rows, row)
						}
					}
					selected++
				}
			}
			audit, err := auditSplit(task, split, rows)
			if err != nil {
				return err
			}
			audits[task+"/"+split] = audit
			if split == "train" {
				smallAudit, err := auditSplit(task, "train", rows[:96])
				if err != nil {
					return err
				}
				audits[task+"/train-small"] = smallAudit
				// Nested eight-cohort control: identical grammar and update budget;
				// the intervention is the number of independent training worlds.
				for _, format := range []string{"direct", "proof"} {
					name := task + "-train-small." + format + ".jsonl"
					if err := writeRows(filepath.Join(out, name), rows[:96], format); err != nil {
						return err
					}
					data, err := os.ReadFile(filepath.Join(out, name))
					if err != nil {
						return err
					}
					files[name] = map[string]any{"rows": 96, "sha256": fmt.Sprintf("%x", sha256.Sum256(data)), "format": format, "split": "train", "nested_control": true}
				}
			}
			if split == "test" {
				sealedSizes[task] = len(rows)
			}
			for _, format := range []string{"direct", "proof"} {
				name := task + "-" + split + "." + format + ".jsonl"
				path := filepath.Join(out, name)
				if err := writeRows(path, rows, format); err != nil {
					return err
				}
				data, err := os.ReadFile(path)
				if err != nil {
					return err
				}
				files[name] = map[string]any{"rows": len(rows), "sha256": fmt.Sprintf("%x", sha256.Sum256(data)), "format": format, "split": split}
			}
			if split == "test" {
				for _, variant := range []string{"reordered", "renamed"} {
					changedCount := 0
					paired := make([]record, 0, len(rows))
					for _, row := range rows {
						derived, err := derive(sceneByID[row.ID], row, variant)
						if err != nil {
							return err
						}
						if err := check(derived.Question); err != nil {
							return err
						}
						if old := usedInputs[derived.Question]; old != "" && old != split {
							return fmt.Errorf("paired input leaked from %s", old)
						}
						if *derived.InputChanged {
							changedCount++
						}
						paired = append(paired, derived)
					}
					for _, format := range []string{"direct", "proof"} {
						name := task + "-test-" + variant + "." + format + ".jsonl"
						path := filepath.Join(out, name)
						if err := writeRows(path, paired, format); err != nil {
							return err
						}
						data, err := os.ReadFile(path)
						if err != nil {
							return err
						}
						files[name] = map[string]any{"rows": len(paired), "sha256": fmt.Sprintf("%x", sha256.Sum256(data)), "format": format, "split": "test", "paired": variant, "changed_inputs": changedCount, "exact_controls": len(paired) - changedCount}
					}
				}
			}
		}
	}
	if err := os.WriteFile(filepath.Join(out, "vocabulary.txt"), []byte(cp.Vocabulary), 0644); err != nil {
		return err
	}
	data, err := json.MarshalIndent(manifest, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(out, "manifest.json"), append(data, '\n'), 0644)
}

func main() {
	out := flag.String("out", "data/reasoning-expansion/v3", "independent versioned output directory")
	vocabulary := flag.String("vocabulary-checkpoint", "out/reasoning-4k.json", "predeclared tokenizer source, never inferred from test answers")
	seed := flag.Int64("seed", 20261128, "fixed dataset seed")
	coverage := flag.String("coverage", "basic", "training coverage: basic (v3-compatible) or all-kinds")
	trainPerKind := flag.Int("train-cohorts-per-kind", 42, "training cohorts per difficulty kind in all-kinds mode")
	devPerKind := flag.Int("dev-cohorts-per-kind", 8, "development cohorts per difficulty kind in all-kinds mode")
	flag.Parse()
	if flag.NArg() != 0 {
		fmt.Fprintln(os.Stderr, "flags only")
		os.Exit(1)
	}
	cfg := defaultGenerationConfig()
	var roots []string
	switch *coverage {
	case "basic":
	case "all-kinds":
		cfg = allKindsGenerationConfig(*trainPerKind, *devPerKind)
		roots = []string{
			"data/reasoning",
			"data/reasoning-expansion/v2",
			"data/reasoning-expansion/probes-v3",
			"data/reasoning-expansion/v3",
		}
	default:
		fmt.Fprintln(os.Stderr, "coverage must be basic or all-kinds")
		os.Exit(2)
	}
	if err := generateWithConfig(*out, *vocabulary, *seed, cfg, roots...); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Println("generated", *out)
}
