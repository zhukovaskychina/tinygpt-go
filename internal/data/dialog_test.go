package data

import (
	"fmt"
	"reflect"
	"strings"
	"testing"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestDialogMasksOnlyAssistantText(t *testing.T) {
	persona := Persona{Name: "乌拉尔的野兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	ex := DialogExample{Messages: []Message{{Role: "user", Content: "你是谁？"}, {Role: "assistant", Content: "我叫乌拉尔的野兔。"}}}
	tok := tokenizer.NewTokenizer(persona.Prefix() + "问：你是谁？\n答：我叫乌拉尔的野兔。\n�")
	ids, mask, err := EncodeDialog(tok, persona, ex)
	if err != nil {
		t.Fatal(err)
	}
	var supervised []int
	for i, id := range ids {
		if mask[i] {
			supervised = append(supervised, id)
		}
	}
	if got := tok.Decode(supervised); got != "我叫乌拉尔的野兔。\n" {
		t.Fatalf("supervised text=%q", got)
	}
	if len(ids) != len(mask) {
		t.Fatal("mask length mismatch")
	}
}

func TestEvaluationCategoryDoesNotEnterModelInput(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：你好\n�")
	ex := DialogExample{Category: "basic", Messages: []Message{{Role: "user", Content: "你好"}, {Role: "assistant", Content: "你好"}}}
	a, ma, err := EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	ex.Category = "out_of_scope"
	b, mb, err := EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(a, b) || !reflect.DeepEqual(ma, mb) {
		t.Fatal("category leaked into model input")
	}
}

func TestHeldOutQuestionsAreNotTrainingQuestions(t *testing.T) {
	seen := map[string]bool{}
	for _, file := range []string{"data/persona/train.jsonl", "data/persona/train-v2.jsonl", "data/persona/train-v3.jsonl"} {
		train, err := ReadJSONL[DialogExample](file)
		if err != nil {
			t.Fatal(err)
		}
		for _, ex := range train {
			for _, m := range ex.Messages {
				if m.Role == "user" {
					seen[m.Content] = true
				}
			}
		}
	}
	for _, file := range []string{"data/persona/dev.jsonl", "data/persona/test.jsonl", "data/persona/probe-v2.jsonl"} {
		cases, err := ReadJSONL[EvalCase](file)
		if err != nil {
			t.Fatal(err)
		}
		for _, c := range cases {
			if !c.Seen && seen[c.Question] {
				t.Fatalf("held-out question present in training: %s", c.ID)
			}
		}
	}
}

func TestHeldOutQuestionsRemainDistinctAfterTokenization(t *testing.T) {
	train, err := ReadJSONL[DialogExample]("data/persona/train-v2.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	p, err := LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	var vocabulary strings.Builder
	vocabulary.WriteString(p.Prefix() + "问：答：\n�")
	for _, ex := range train {
		for _, m := range ex.Messages {
			vocabulary.WriteString(m.Content)
		}
	}
	tok := tokenizer.NewTokenizer(vocabulary.String())
	seen := map[string]bool{}
	for _, ex := range train {
		for _, m := range ex.Messages {
			if m.Role == "user" {
				ids, err := tok.Encode(m.Content)
				if err != nil {
					t.Fatal(err)
				}
				seen[fmt.Sprint(ids)] = true
			}
		}
	}
	for _, file := range []string{"data/persona/dev.jsonl", "data/persona/test.jsonl"} {
		cases, err := ReadJSONL[EvalCase](file)
		if err != nil {
			t.Fatal(err)
		}
		for _, c := range cases {
			ids, err := tok.EncodeUnknown(c.Question)
			if err != nil {
				t.Fatal(err)
			}
			if !c.Seen && seen[fmt.Sprint(ids)] {
				t.Fatalf("token-level overlap: %s", c.ID)
			}
		}
	}
}

func TestChatEncodingAllowsUnknownWithoutChangingStrictTokenizer(t *testing.T) {
	tok := tokenizer.NewTokenizer("我�")
	if _, err := tok.Encode("你"); err == nil {
		t.Fatal("strict Encode changed")
	}
	ids, err := tok.EncodeUnknown("我你")
	if err != nil {
		t.Fatal(err)
	}
	if tok.Decode(ids) != "我�" {
		t.Fatalf("unexpected encoding %v", ids)
	}
}

func TestChatWindowKeepsPersonaAndLatestQuestion(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	history := []Message{{Role: "user", Content: strings.Repeat("旧", 40)}, {Role: "assistant", Content: "旧回答"}, {Role: "user", Content: "近问题"}, {Role: "assistant", Content: "近回答"}}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：旧回答近问题新你是谁？\n�")
	limit := len([]rune(p.Prefix()+"问：你是谁？\n答：")) + 2
	ids, err := ChatPrompt(tok, p, history, "你是谁？", limit)
	if err != nil {
		t.Fatal(err)
	}
	text := tok.Decode(ids)
	if !strings.Contains(text, p.Prefix()) || !strings.HasSuffix(text, "问：你是谁？\n答：") || strings.Contains(text, "旧") {
		t.Fatalf("bad prompt %q", text)
	}
}

func TestReplyReservesAnswerSpace(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：问题\n�")
	text := p.Prefix() + "问：问题\n答："
	model, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: len([]rune(text)) + 1, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = Reply(model, tok, p, nil, "问题", 4, .2, 42); err == nil {
		t.Fatal("accepted prompt that leaves no answer space")
	}
}

func TestFinalAnswerWeightOnlyAppliesToAssistantField(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	ex := DialogExample{Messages: []Message{{Role: "user", Content: "；答案：否。"}, {Role: "assistant", Content: "推导：已知；答案：是。"}}}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：\n；答案推导已知是否。")
	ids, mask, err := EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	weights := AnswerWeights(tok, ids, mask, 8)
	var boosted []int
	for i, w := range weights {
		if w != 1 {
			if w != 8 || !mask[i] {
				t.Fatal("wrong weight")
			}
			boosted = append(boosted, ids[i])
		}
	}
	if tok.Decode(boosted) != "是。" {
		t.Fatalf("boosted %q", tok.Decode(boosted))
	}
	plain := tokenizer.NewTokenizer("你好")
	for _, w := range AnswerWeights(plain, []int{2, 3}, []bool{true, true}, 8) {
		if w != 1 {
			t.Fatal("missing marker must preserve unit weights")
		}
	}
}
