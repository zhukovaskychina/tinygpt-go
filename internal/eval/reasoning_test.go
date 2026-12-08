package eval

import (
	"math"
	"os"
	"strings"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestStrictReasonAnswer(t *testing.T) {
	for _, c := range []struct {
		text, want string
		valid      bool
	}{{"推导：物品随人移动；答案：教室。", "教室", true}, {"推导：还有两个地点；答案：无法确定。", "无法确定", true}, {"答案：是。", "", false}, {"推导：答案是教室；答案：厨房。", "厨房", true}, {"推导：比较；答案：是；答案：否。", "", false}, {"推导：比较；答案：是。其实是否。", "", false}, {"推导：；答案：是。", "", false}, {"推导：比较；答案：是。\n", "", false}} {
		got, err := data.ParseReasonAnswer(c.text)
		if (err == nil) != c.valid || got != c.want {
			t.Fatalf("%q got %q %v", c.text, got, err)
		}
	}
}

func TestStrictReasonRejectsLimitAfterTrailingSpaces(t *testing.T) {
	raw := "推导：已知；答案：是。" + strings.Repeat(" ", 40)
	cleaned := strings.TrimSpace(raw)
	if _, err := ParseDecodedReason(cleaned, generate.DecodeStatus{Reason: "limit", Generated: len([]rune(raw))}); err == nil {
		t.Fatal("trimmed answer bypassed output limit")
	}
	if got, err := ParseDecodedReason(cleaned, generate.DecodeStatus{Reason: "stop", Generated: len([]rune(raw))}); err != nil || got != "是" {
		t.Fatal("valid stopped answer rejected", got, err)
	}
}

func TestStrictReasonRejectsExtraPunctuation(t *testing.T) {
	for _, suffix := range []string{"是.。", "是。.", "是..", "是:否。", "是;否。"} {
		if _, err := data.ParseReasonAnswer("推导：比较；答案：" + suffix); err == nil {
			t.Fatalf("accepted %q", suffix)
		}
	}
}
func TestReasoningDatasetIsolationAndVocabulary(t *testing.T) {
	inventory, err := os.ReadFile("data/reasoning/vocabulary.txt")
	if err != nil {
		t.Fatal(err)
	}
	tok := tokenizer.NewTokenizer(string(inventory))
	owners := map[string]string{}
	questions := map[string]bool{}
	trainedChars := map[rune]bool{}
	for _, set := range []string{"train", "dev", "test"} {
		cases, err := data.ReadJSONL[ReasonCase]("data/reasoning/" + set + ".jsonl")
		if err != nil {
			t.Fatal(err)
		}
		want := 6000
		if set == "dev" {
			want = 600
		}
		if set == "test" {
			want = 1200
		}
		if len(cases) != want {
			t.Fatal("wrong sample count")
		}
		dialogs, err := data.ReadJSONL[data.DialogExample]("data/reasoning/" + set + ".jsonl")
		if err != nil {
			t.Fatal(err)
		}
		p, err := data.LoadPersona("data/persona/rabbit.json")
		if err != nil {
			t.Fatal(err)
		}
		for _, d := range dialogs {
			if set == "train" {
				for _, m := range d.Messages {
					for _, ch := range m.Content {
						trainedChars[ch] = true
					}
				}
			}
			ids, _, err := data.EncodeDialog(tok, p, d)
			if err != nil {
				t.Fatalf("%s: %v", d.ID, err)
			}
			if len(ids) > 256 {
				t.Fatalf("%s: exceeds 256 training tokens", d.ID)
			}
		}
		for _, c := range cases {
			if prev, ok := owners[c.Group]; ok && prev != set {
				t.Fatalf("cross-split scene %s", c.Group)
			}
			owners[c.Group] = set
			if questions[c.Question] {
				t.Fatal("duplicate question")
			}
			questions[c.Question] = true
			if _, err := tok.Encode(c.Question); err != nil {
				t.Fatalf("%s: %v", c.ID, err)
			}
			if set != "train" {
				for _, ch := range c.Question {
					if !trainedChars[ch] {
						t.Fatalf("%s uses an untrained character %q", c.ID, ch)
					}
				}
			}
			if c.Template < 0 || c.Template > 4 || set == "train" && c.Template > 1 || set == "dev" && c.Template != 2 || set == "test" && c.Template < 3 {
				t.Fatal("template split violated")
			}
		}
	}
}
func TestGreedyUsesArgmaxAndExcludesBOS(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	for _, p := range m.Parameters {
		p.Data = 0
	}
	for _, b := range m.FinalBeta {
		b.Data = 1
	}
	for _, row := range m.Head {
		for j := range row {
			row[j].Data = 0
		}
	}
	// Highest tokenizer.BOS logit must be ignored. Token 3 must beat token2 deterministically.
	for i := range m.Head {
		m.Head[i][0].Data = 100
		m.Head[i][2].Data = 1
		m.Head[i][3].Data = 2
	}
	a, err := generate.DecodeIDs(m, []int{tokenizer.BOS}, 2, 1, 1, -1, true)
	if err != nil {
		t.Fatal(err)
	}
	b, err := generate.DecodeIDs(m, []int{tokenizer.BOS}, 2, 1, 999, -1, true)
	if err != nil {
		t.Fatal(err)
	}
	if len(a) != 3 || a[1] != 3 || a[2] != 3 || b[1] != 3 || b[2] != 3 {
		t.Fatalf("not greedy: %v %v", a, b)
	}
	if _, err := generate.DecodeIDs(m, []int{tokenizer.BOS}, 1, math.NaN(), 1, -1, true); err == nil {
		t.Fatal("nonfinite accepted")
	}
}

func TestEarlierCurriculaDoNotLeakFinalTestScenes(t *testing.T) {
	test, err := data.ReadJSONL[ReasonCase]("data/reasoning/test.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	heldout := map[string]bool{}
	for _, c := range test {
		heldout[c.Group] = true
	}
	for _, file := range []string{"data/reasoning-v2/stage1.jsonl", "data/reasoning-v3/stage1.jsonl", "data/reasoning-v4/stage1.jsonl"} {
		rows, err := data.ReadJSONL[ReasonCase](file)
		if err != nil {
			t.Fatal(err)
		}
		for _, r := range rows {
			if heldout[r.Group] {
				t.Fatalf("earlier curriculum leaked %s", r.Group)
			}
		}
	}
}

func TestDecoderReportsRealStopOrLimit(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	for _, p := range m.Parameters {
		p.Data = 0
	}
	for _, p := range m.FinalBeta {
		p.Data = 1
	}
	for _, greedy := range []bool{false, true} {
		for i := range m.Head {
			m.Head[i][3].Data = 100
			m.Head[i][tokenizer.EOS].Data = 0
		}
		m.ResetInferenceWeights()
		var status generate.DecodeStatus
		ids, err := generate.DecodeIDsStatus(m, []int{tokenizer.BOS}, 4, 1, 42, -1, greedy, &status)
		if err != nil || status.Reason != "limit" || status.Generated != 4 || len(ids) != 5 {
			t.Fatalf("limit: %v %+v %v", ids, status, err)
		}
		for i := range m.Head {
			m.Head[i][3].Data = 0
			m.Head[i][tokenizer.EOS].Data = 100
		}
		m.ResetInferenceWeights()
		ids, err = generate.DecodeIDsStatus(m, []int{tokenizer.BOS}, 4, 1, 42, -1, greedy, &status)
		if err != nil || status.Reason != "stop" || status.Generated != 0 || len(ids) != 1 {
			t.Fatalf("stop: %v %+v %v", ids, status, err)
		}
	}
}

func smallModel(t *testing.T) *model.GPT {
	t.Helper()
	m, err := model.NewGPT(model.Config{VocabSize: 5, Context: 4, Dim: 4, Heads: 2, Layers: 1}, 7)
	if err != nil {
		t.Fatal(err)
	}
	return m
}

// TestStrictEquationAnswer 校验方程答案的严格格式：必须是 <变量>=<整数>。
func TestStrictEquationAnswer(t *testing.T) {
	for _, c := range []struct {
		text, want string
		valid      bool
	}{
		{"推导：两边同时减5；答案：x=7。", "x=7", true},
		{"推导：两边同时除以2；答案：x=4。", "x=4", true},
		{"推导：两边同时减8；答案：x=-3。", "x=-3", true},
		{"推导：；答案：x=7。", "", false},
		{"推导：两边减5；答案：x=。", "", false},
		{"推导：两边减5；答案：7。", "", false},
		{"推导：两边减5；答案：x=7.5。", "", false},
		{"推导：两边减5；答案：x=7；答案：x=7。", "", false},
		{"推导：两边减5；答案：X=7。", "", false},
	} {
		got, err := data.ParseEquationAnswer(c.text)
		if (err == nil) != c.valid || got != c.want {
			t.Fatalf("%q got %q %v", c.text, got, err)
		}
	}
}
