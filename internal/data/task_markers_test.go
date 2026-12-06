package data

import (
	"strings"
	"testing"
	"tinygpt/internal/tokenizer"
)

func TestCurrentPromptPathsEncodeMarkerFreeRolesAndToolJSON(t *testing.T) {
	p := Persona{Name: "兔", City: "沪", Grade: "三", Father: "爸"}
	tool := `{"arguments":{"a":2,"b":3},"call_id":"c1","name":"add"}`
	history := []Message{{Role: "user", Content: "【对话】你好【作文】"}, {Role: "assistant", Content: "【推理】" + tool + "【工具】"}}
	question := "【重点】请【解题】继续【推导】。"
	want := p.Prefix() + "问：你好\n答：" + tool + "\n问：【重点】请继续。\n答："
	tok := tokenizer.NewTokenizer(want + "【对话】【作文】【解题】【推理】【工具】【推导】好�")
	chat, err := ChatPrompt(tok, p, history, question, 2048)
	if err != nil {
		t.Fatal(err)
	}
	if got := tok.Decode(chat); got != want {
		t.Fatalf("CLI prompt=%q, want=%q", got, want)
	}
	api, err := BuildChatPrefix(tok, p, append(append([]Message{}, history...), Message{Role: "user", Content: question}))
	if err != nil {
		t.Fatal(err)
	}
	if got := tok.Decode(api); got != want {
		t.Fatalf("API prompt=%q, want=%q", got, want)
	}
	ex := DialogExample{Category: "【工具】", Messages: append(append([]Message{}, history...), Message{Role: "user", Content: question}, Message{Role: "assistant", Content: "【推导】好"})}
	ids, mask, err := EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	if got := tok.Decode(ids); got != want+"好\n" {
		t.Fatalf("training prompt=%q", got)
	}
	if ids[len(ids)-1] != tokenizer.EOS || !mask[len(mask)-1] {
		t.Fatal("lost supervised EOS")
	}
	if history[0].Content != "【对话】你好【作文】" {
		t.Fatal("mutated caller history/raw evidence")
	}
}

func TestCurrentPromptPathsCheckLaterAssistantAndPersona(t *testing.T) {
	p := Persona{Name: "兔【作文】", City: "沪", Grade: "三", Father: "爸"}
	h := []Message{{Role: "user", Content: "旧"}, {Role: "assistant", Content: "旧【工具】答"}, {Role: "user", Content: "近【对话】"}, {Role: "assistant", Content: "近【推理】答"}}
	want := "角色：我叫兔，在沪上小学三。我爸爸叫爸。\n问：旧\n答：旧答\n问：近\n答：近答\n问：新\n答："
	tok := tokenizer.NewTokenizer(want + "【对话】【作文】【解题】【推理】【工具】【推导】�")
	ids, err := ChatPrompt(tok, p, h, "新【解题】【推导】", 2048)
	if err != nil {
		t.Fatal(err)
	}
	if got := tok.Decode(ids); got != want {
		t.Fatalf("prompt=%q", got)
	}
	for _, marker := range []string{"【对话】", "【作文】", "【解题】", "【推理】", "【工具】", "【推导】"} {
		if strings.Contains(tok.Decode(ids), marker) {
			t.Fatal("marker reached tokenizer")
		}
	}
	if _, err = BuildChatPrefix(tok, p, []Message{{Role: "user", Content: "【工具】"}}); err == nil {
		t.Fatal("empty normalized API message accepted")
	}
	if _, err = ChatPrompt(tok, p, nil, "【工具】", 2048); err == nil {
		t.Fatal("empty normalized CLI question accepted")
	}
}
