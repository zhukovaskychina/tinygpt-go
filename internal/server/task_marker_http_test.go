package server

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestHTTPCurrentPromptNormalizesAllRolesAndPreservesRawModelOutput(t *testing.T) {
	p := data.Persona{Name: "兔", City: "沪", Grade: "三", Father: "爸"}
	tool := `{"arguments":{"a":2,"b":3},"call_id":"c1","name":"add"}`
	want := p.Prefix() + "问：你好\n答：" + tool + "\n问：【重点】继续\n答："
	tok := tokenizer.NewTokenizer(want + "【对话】【作文】【解题】【推理】【工具】【推导】�")
	called := false
	s := newTestChatServer(t, context.Background(), func(_ context.Context, _ *model.GPT, actual *tokenizer.Tokenizer, prefix []int, _ generate.GenerationOptions, emit func(string) error) (generate.GenerationResult, error) {
		called = true
		if got := actual.Decode(prefix); got != want {
			t.Fatalf("actual model prompt=%q, want=%q", got, want)
		}
		return generate.GenerationResult{FinishReason: "stop", PromptTokens: len(prefix), CompletionTokens: 1}, emit("【工具】原始回答")
	})
	loaded := s.models["test-rabbit"]
	dummy, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 1, Layers: 1}, 1)
	if err != nil {
		t.Fatal(err)
	}
	loaded.model = dummy
	loaded.tokenizer = tok
	loaded.persona = p
	s.models["test-rabbit"] = loaded
	body, _ := json.Marshal(map[string]any{"model": "test-rabbit", "messages": []data.Message{{Role: "user", Content: "【对话】你好【作文】"}, {Role: "assistant", Content: "【推理】" + tool + "【工具】"}, {Role: "user", Content: "【重点】继【解题】续【推导】"}}})
	rec := recordChat(s, string(body))
	if rec.Code != 200 || !called {
		t.Fatalf("HTTP %d: %s", rec.Code, rec.Body.String())
	}
	if !strings.Contains(rec.Body.String(), "【工具】原始回答") {
		t.Fatal("silently cleaned raw model output")
	}
}
