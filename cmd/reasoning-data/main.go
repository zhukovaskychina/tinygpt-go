// Synthetic Chinese tasks inspired by task families, not a copy of bAbI data.
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/rand"
	"os"
	"path/filepath"
	"sort"
	"strings"
	r "tinygpt/internal/reasoning"
)

var people = func() []string {
	var names []string
	for _, a := range "甲乙丙丁戊己庚辛" {
		names = append(names, "小"+string(a))
		for _, b := range "甲乙丙丁戊己庚辛" {
			names = append(names, string([]rune{a, b}))
		}
	}
	return names
}()
var objects = []string{"红球", "蓝球", "黄球", "白球", "黑球", "绿球", "苹果", "书本", "紫球", "橙球", "粉球", "灰球", "木盒", "纸盒", "铅笔", "橡皮", "书包", "杯子", "尺子", "帽子", "水杯", "石块", "积木", "香蕉"}
var places = []string{"厨房", "卧室", "教室", "花园", "客厅", "书房"}
var prefixes = []string{"", "想想。", "请读题。", "先看这些话。", "请根据已知信息回答。", "我们来看一道题。", "小兔，想一想。", "题目如下：", "仔细看题，然后回答。", "一个问题，按前面的条件判断。", "只根据已知条件回答问题。", "最后想一下，再回答。", "用自己的方法回答。", "小兔儿，想想。", "请按这条信息回答。"}

type message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}
type sample struct {
	ID         string    `json:"id"`
	Category   string    `json:"category"`
	Messages   []message `json:"messages"`
	Task       string    `json:"task"`
	Difficulty string    `json:"difficulty"`
	Question   string    `json:"question"`
	Answer     string    `json:"answer"`
	Group      string    `json:"group"`
	Template   int       `json:"template"`
	Trace      string    `json:"trace"`
}

func split(group string) string {
	h := sha256.Sum256([]byte(group))
	n := int(h[0]) % 10
	if n == 8 {
		return "dev"
	}
	if n == 9 {
		return "test"
	}
	return "train"
}
func main() {
	if err := generate(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func makeSample(rng *rand.Rand, task, difficulty string, variant int) sample {
	depth := 1
	if difficulty == "two" {
		depth = 2
	}
	if difficulty == "three" || difficulty == "variation" {
		depth = 3
	}
	names := rng.Perm(len(people))
	items := rng.Perm(len(objects))
	locs := rng.Perm(len(places))
	p, obj := people[names[0]], objects[items[0]]
	start, dest, last := places[locs[0]], places[locs[1]], places[locs[2]]
	var facts, q, answer, trace, group string
	switch task {
	case "position":
		w := r.NewWorld()
		w.People[p] = start
		w.Places[obj] = start
		facts = p + "在" + start + "。" + obj + "在" + start + "。"
		trace = "物品的位置已说明"
		actions := []r.Action{}
		if depth >= 2 {
			actions = append(actions, r.Action{Kind: "take", Person: p, Object: obj}, r.Action{Kind: "move", Person: p, Place: dest})
			trace = "拿着的物品随人移动"
		}
		drop := depth >= 3 && rng.Intn(2) == 0
		if depth >= 3 {
			if drop {
				actions = append(actions, r.Action{Kind: "drop", Person: p, Object: obj})
				trace = "放下后物品留在原地"
			}
			actions = append(actions, r.Action{Kind: "move", Person: p, Place: last})
		}
		for _, a := range actions {
			if err := w.Apply(a); err != nil {
				panic(err)
			}
			switch a.Kind {
			case "take":
				facts += p + "拿起" + obj + "。"
			case "drop":
				facts += p + "放下" + obj + "。"
			case "move":
				facts += p + "走到" + a.Place + "。"
			}
		}
		answer = w.Where(obj)
		trace = obj + "在" + answer
		if depth >= 2 {
			trace = obj + "随" + p + "移动到" + answer
		}
		if drop {
			trace = "放下后" + obj + "留在" + answer
		}
		q = obj + "现在在哪里？"
		if variant == 0 {
			q = []string{obj + "现在在哪里？", obj + "在哪里？", obj + "现在在哪儿？"}[rng.Intn(3)]
		}
		if variant == 1 {
			q = []string{obj + "在哪个地方？", obj + "所在地点是什么？", obj + "最后在什么地方？"}[rng.Intn(3)]
		}
		if variant >= 2 {
			q = "现在" + obj + "在哪个地方？"
		}
		if variant >= 3 {
			q = "请问" + obj + "目前在哪儿？"
		}
		if variant >= 4 {
			q = "最后，" + obj + "留在哪个地点？"
		}
		group = fmt.Sprintf("position/%s/%s/%s/%v", p, obj, start, actions)
	case "size":
		nodes := []string{objects[items[0]], objects[items[1]], objects[items[2]], objects[items[3]], objects[items[4]], objects[items[5]]}
		edges := []r.Edge{}
		for i := 0; i < depth; i++ {
			edges = append(edges, r.Edge{Greater: nodes[i], Lesser: nodes[i+1]})
		}
		coreKey := r.EdgeKey(edges)
		if difficulty == "variation" {
			edges = append(edges, r.Edge{Greater: nodes[4], Lesser: nodes[5]})
		}
		// Facts may be reordered because they are timeless relations.
		if variant%2 == 1 {
			rng.Shuffle(len(edges), func(i, j int) { edges[i], edges[j] = edges[j], edges[i] })
		}
		for _, e := range edges {
			facts += e.Greater + "比" + e.Lesser + "大。"
		}
		a, b := nodes[0], nodes[depth]
		kind := rng.Intn(3)
		if kind == 1 {
			a, b = b, a
		}
		if kind == 2 {
			b = nodes[4]
		}
		answer, _ = r.Compare(edges, a, b)
		trace = "大小关系可以逐步传递"
		if answer == r.Unknown {
			trace = "不能确定" + a + "与" + b + "的大小关系"
		} else {
			var steps []string
			for i := 0; i < depth; i++ {
				steps = append(steps, nodes[i]+"大于"+nodes[i+1])
			}
			conclusion := a + "大于" + b
			if answer == "否" {
				conclusion = a + "小于" + b
			}
			trace = strings.Join(steps, "，") + "，" + conclusion
		}
		q = a + "比" + b + "大吗？"
		if variant == 1 {
			q = a + "大于" + b + "吗？"
		}
		if variant >= 2 {
			q = "根据这些信息，" + q
		}
		if variant >= 3 {
			q = "请判断：" + q
		}
		if variant >= 4 {
			q = "只看前面的话，" + q
		}
		group = "size/" + coreKey
	case "information":
		kind := rng.Intn(3)
		target := rng.Intn(len(places))
		possible := []string{}
		excluded := ""
		switch kind {
		case 0:
			possible = []string{start}
			facts = p + "在" + start + "。"
			trace = "已明确说明所在地点"
		case 1:
			excluded = start
			facts = p + "不在" + start + "。"
			trace = "不能从不在一处猜出另一处"
		case 2:
			possible = []string{start, dest}
			sort.Strings(possible)
			facts = p + "在" + possible[0] + "或" + possible[1] + "。"
			trace = "需要区分可能与确定"
		}
		answer = r.Locate(possible, excluded, places[target])
		if answer == "是" {
			trace = p + "在" + places[target]
		} else if answer == "否" {
			trace = p + "不在" + places[target]
		} else {
			trace = "不能确定" + p + "在" + places[target]
		}
		q = p + "在" + places[target] + "吗？"
		if variant == 1 {
			q = "请告诉我，" + q
		}
		if variant >= 2 {
			q = "按前面的信息，" + q
		}
		if variant >= 3 {
			q = "请回答：" + q
		}
		if variant >= 4 {
			q = "只根据已知条件，" + q
		}
		group = fmt.Sprintf("information/%s/%v/%s", p, possible, excluded)
	}
	// Difficulty reflects distractors/support complexity, not a fabricated hop count.
	if difficulty == "variation" || task == "information" && depth >= 2 {
		facts = people[names[1]] + "在" + places[locs[3]] + "。" + facts
	}
	if task == "information" && depth >= 3 {
		facts += people[names[2]] + "不在" + places[locs[4]] + "。"
	}
	if variant == 1 {
		facts = strings.ReplaceAll(facts, "走到", "走进")
	}
	// Vary lengths independently of labels to avoid an absolute-position shortcut.
	q = prefixes[rng.Intn(len(prefixes))] + facts + strings.Repeat(" ", rng.Intn(4)) + q
	response := "推导：" + trace + "；答案：" + answer + "。"
	return sample{Category: task + "-" + difficulty, Messages: []message{{"user", q}, {"assistant", response}}, Task: task, Difficulty: difficulty, Question: q, Answer: answer, Group: group, Template: variant, Trace: trace}
}

func write(path string, rows any) error {
	data, err := json.MarshalIndent(rows, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0644)
}
func jsonl(path string, rows []sample) error {
	var b strings.Builder
	for _, s := range rows {
		data, err := json.Marshal(s)
		if err != nil {
			return err
		}
		b.Write(data)
		b.WriteByte('\n')
	}
	return os.WriteFile(path, []byte(b.String()), 0644)
}
func generate() error {
	dir := "data/reasoning"
	if err := os.MkdirAll(dir, 0755); err != nil {
		return err
	}
	rng := rand.New(rand.NewSource(20261127))
	sets := map[string][]sample{}
	seen := map[string]bool{}
	for _, set := range []string{"train", "dev", "test"} {
		for _, difficulty := range []string{"basic", "two", "three", "variation"} {
			for _, task := range []string{"position", "size", "information"} {
				count := 100
				if set == "dev" {
					count = 50
				}
				if set == "train" {
					count = 600
					if difficulty == "variation" {
						count = 200
					}
				}
				labels := map[string]int{}
				added := 0
				for tries := 0; added < count; tries++ {
					if tries > 2000000 {
						return fmt.Errorf("insufficient distinct scenes: %s %s %s", set, task, difficulty)
					}
					variant := rng.Intn(2)
					if set == "dev" {
						variant = 2
					}
					if set == "test" {
						variant = 3
					}
					if difficulty == "variation" && set == "test" {
						variant = 4
					}
					s := makeSample(rng, task, difficulty, variant)
					if split(s.Group) != set || seen[s.Question] {
						continue
					}
					labelCount := 3
					if task == "position" {
						labelCount = len(places)
					}
					if labels[s.Answer] >= (count+labelCount-1)/labelCount {
						continue
					}
					if len([]rune(s.Question+s.Messages[1].Content)) > 220 {
						return fmt.Errorf("oversized example")
					}
					s.ID = fmt.Sprintf("%s-%s-%s-%04d", set, task, difficulty, added+1)
					sets[set] = append(sets[set], s)
					seen[s.Question] = true
					labels[s.Answer]++
					added++
				}
			}
		}
	}
	for _, set := range []string{"train", "dev", "test"} {
		if err := jsonl(filepath.Join(dir, set+".jsonl"), sets[set]); err != nil {
			return err
		}
	}
	paired, err := ablations(sets["test"])
	if err != nil {
		return err
	}
	if err := jsonl(filepath.Join(dir, "dev-seen-words.jsonl"), developerSeenWords(sets["dev"])); err != nil {
		return err
	}
	for _, name := range []string{"ablation-no-noise.jsonl", "ablation-seen-words.jsonl", "ablation-renamed.jsonl"} {
		if err := jsonl(filepath.Join(dir, name), paired[name]); err != nil {
			return err
		}
	}
	stage1, stage2 := []sample{}, []sample{}
	replay := map[string]int{}
	for _, s := range sets["train"] {
		if s.Difficulty == "basic" {
			stage1 = append(stage1, s)
			if replay[s.Task] < 257 {
				copy := s
				copy.Category = s.Task
				stage2 = append(stage2, copy)
				replay[s.Task]++
			}
		}
		if s.Difficulty == "two" {
			copy := s
			copy.Category = s.Task
			stage2 = append(stage2, copy)
		}
	}
	if err := jsonl(filepath.Join(dir, "stage1.jsonl"), stage1); err != nil {
		return err
	}
	if err := jsonl(filepath.Join(dir, "stage2.jsonl"), stage2); err != nil {
		return err
	}
	// Decision curriculum removes answer-revealing rationale tokens under teacher
	// forcing; all labels must be inferred from the question and identical prefix.
	for _, entry := range []struct {
		name string
		rows []sample
	}{{"decision-stage1.jsonl", stage1}, {"decision-stage2.jsonl", stage2}, {"decision-train.jsonl", sets["train"]}} {
		rows := make([]sample, len(entry.rows))
		for i, s := range entry.rows {
			s.Trace = "根据已知信息判断"
			s.Messages = []message{{"user", s.Question}, {"assistant", "推导：" + s.Trace + "；答案：" + s.Answer + "。"}}
			rows[i] = s
		}
		if err := jsonl(filepath.Join(dir, entry.name), rows); err != nil {
			return err
		}
	}
	for _, task := range []string{"position", "size", "information"} {
		var rows []sample
		for _, s := range stage1 {
			if s.Task == task {
				rows = append(rows, s)
			}
		}
		if err := jsonl(filepath.Join(dir, "smoke-"+task+".jsonl"), rows); err != nil {
			return err
		}
	}
	// Declared vocabulary comes from domain words/templates/persona training, not eval rows.
	inventory := strings.Join(append(append(people, objects...), places...), "") + strings.Join(prefixes, "") + " 角色：问答我叫乌拉尔的野兔，在上海上小学三年级。爸爸zhukovasky\n�推导物品的位置已明确说明所在拿着随人移动放下后留原地大小关系可以逐步传递两者没有连通需要区分能与确定不能从不一处猜出另一现在里哪个方请目前哪儿最后地点根据这些信息判断只看话按回答已知条件来走到进起吗？；或是是否无法确定"
	personaData, err := os.ReadFile("data/persona/train-v2.jsonl")
	if err != nil {
		return err
	}
	// Decode only training text, excluding JSON keys and metadata.
	for _, line := range strings.Split(strings.TrimSpace(string(personaData)), "\n") {
		var row sample
		if err := json.Unmarshal([]byte(line), &row); err != nil {
			return err
		}
		for _, m := range row.Messages {
			inventory += m.Content
		}
	}
	chars := map[rune]bool{}
	for _, ch := range inventory {
		chars[ch] = true
	}
	ordered := make([]rune, 0, len(chars))
	for ch := range chars {
		ordered = append(ordered, ch)
	}
	sort.Slice(ordered, func(i, j int) bool { return ordered[i] < ordered[j] })
	if err := os.WriteFile(filepath.Join(dir, "vocabulary.txt"), []byte(string(ordered)), 0644); err != nil {
		return err
	}
	manifest := map[string]any{"seed": 20261127, "origin": "locally authored synthetic Chinese tasks; no copied public dataset", "split": "SHA256(canonical scene)[0] mod 10: 0..7 train,8 dev,9 test; shared scenes never cross splits", "templates": "train0/1,dev2,test3/4; variation subgroups share characters", "files": map[string]any{}}
	manifest["version"] = 5
	manifest["paired_ablations"] = "300 variation scenes each: remove distractors, use trained query family, rename entities into test-only canonical scene groups; rename seed20261128"
	distributions := map[string]map[string]int{}
	for _, set := range []string{"train", "dev", "test"} {
		distributions[set] = map[string]int{}
		for _, s := range sets[set] {
			distributions[set][s.Task+"/"+s.Difficulty+"/"+s.Answer]++
		}
	}
	manifest["distributions"] = distributions
	manifest["stage2_basic_fraction"] = 771.0 / 2571.0
	manifest["length_augmentation"] = "shared neutral prefixes and 0..3 spaces; no answer-dependent length"
	for _, name := range []string{"train.jsonl", "dev.jsonl", "test.jsonl", "stage1.jsonl", "stage2.jsonl", "vocabulary.txt", "ablation-no-noise.jsonl", "ablation-seen-words.jsonl", "ablation-renamed.jsonl", "decision-stage1.jsonl", "decision-stage2.jsonl", "decision-train.jsonl", "dev-seen-words.jsonl"} {
		data, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			return err
		}
		hash := sha256.Sum256(data)
		manifest["files"].(map[string]any)[name] = map[string]any{"sha256": hex.EncodeToString(hash[:]), "bytes": len(data)}
	}
	for _, set := range []string{"train", "dev", "test"} {
		fmt.Printf("%s=%d\n", set, len(sets[set]))
	}
	return write(filepath.Join(dir, "manifest.json"), manifest)
}
