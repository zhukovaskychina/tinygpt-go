package data

import (
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"tinygpt/internal/autograd"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

type Persona struct {
	Name   string `json:"name"`
	City   string `json:"city"`
	Grade  string `json:"grade"`
	Father string `json:"father"`
}

func (p Persona) Prefix() string {
	return fmt.Sprintf("角色：我叫%s，在%s上小学%s。我爸爸叫%s。\n", p.Name, p.City, p.Grade, p.Father)
}
func LoadPersona(path string) (Persona, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return Persona{}, err
	}
	return ParsePersona(data)
}

func ParsePersona(data []byte) (Persona, error) {
	var p Persona
	if err := json.Unmarshal(data, &p); err != nil {
		return p, err
	}
	if p.Name == "" || p.City == "" || p.Grade == "" || p.Father == "" {
		return p, fmt.Errorf("persona requires name, city, grade and father")
	}
	return p, nil
}

type Message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}
type DialogExample struct {
	ID           string    `json:"id"`
	Category     string    `json:"category"`             // 整理和评估用，不拼入模型输入。
	Difficulty   string    `json:"difficulty,omitempty"` // 课程采样元数据，不拼入模型输入。
	Group        string    `json:"group,omitempty"`      // 可选反事实场景分组，仅用于训练采样。
	Question     string    `json:"question,omitempty"`   // 可选题目元数据，仅供离线训练采样。
	Answer       string    `json:"answer,omitempty"`     // 可选答案元数据，仅供离线训练采样。
	FactScene    string    `json:"fact_scene,omitempty"` // 可选结构元数据，仅供训练样本配对和离线审计。
	QuerySubject string    `json:"query_subject,omitempty"`
	QueryObject  string    `json:"query_object,omitempty"`
	Messages     []Message `json:"messages"`
}

// Only training uses this weighting. User text cannot activate an answer span.
func AnswerWeights(tok *tokenizer.Tokenizer, ids []int, mask []bool, weight float64) []float64 {
	weights := make([]float64, len(ids))
	for i := range weights {
		weights[i] = 1
	}
	marker, err := tok.Encode("；答案：")
	if err != nil {
		return weights
	}
	active := false
	for i, id := range ids {
		weights[i] = 1
		line, _ := tok.SingleRuneID('\n')
		if !mask[i] || id == tokenizer.EOS || id == line {
			active = false
			continue
		}
		if active {
			weights[i] = weight
		}
		if i+1 >= len(marker) {
			match := true
			for j, m := range marker {
				index := i + 1 - len(marker) + j
				if ids[index] != m || !mask[index] {
					match = false
					break
				}
			}
			if match {
				active = true
			}
		}
	}
	return weights
}

func EncodeDialog(tok *tokenizer.Tokenizer, p Persona, ex DialogExample) ([]int, []bool, error) {
	ids, mask := []int{tokenizer.BOS}, []bool{false}
	appendText := func(text string, supervise bool) error {
		if err := ValidateNoTaskMarkers(text); err != nil {
			return err
		}
		part, err := tok.Encode(text)
		if err != nil {
			return err
		}
		ids = append(ids, part...)
		for range part {
			mask = append(mask, supervise)
		}
		return nil
	}
	if err := appendText(NormalizeModelText(p.Prefix()), false); err != nil {
		return nil, nil, err
	}
	if len(ex.Messages) == 0 || len(ex.Messages)%2 != 0 {
		return nil, nil, fmt.Errorf("dialog must contain complete user/assistant pairs")
	}
	for i, m := range NormalizeMessagesForModel(ex.Messages) {
		expected, label := "user", "问："
		if i%2 == 1 {
			expected, label = "assistant", "答："
		}
		if m.Role != expected || strings.TrimSpace(m.Content) == "" || strings.ContainsAny(m.Content, "\r\n") {
			return nil, nil, fmt.Errorf("invalid dialog message %d", i)
		}
		if err := appendText(label, false); err != nil {
			return nil, nil, err
		}
		if err := appendText(m.Content+"\n", m.Role == "assistant"); err != nil {
			return nil, nil, err
		}
	}
	return append(ids, tokenizer.EOS), append(mask, true), nil
}

func ChatPrompt(tok *tokenizer.Tokenizer, p Persona, history []Message, question string, context int) ([]int, error) {
	question = NormalizeModelText(question)
	history = NormalizeMessagesForModel(history)
	if strings.TrimSpace(question) == "" {
		return nil, fmt.Errorf("empty question")
	}
	if len(history)%2 != 0 {
		return nil, fmt.Errorf("history must contain complete turns")
	}
	for {
		var b strings.Builder
		b.WriteString(NormalizeModelText(p.Prefix()))
		for i, m := range history {
			role, label := "user", "问："
			if i%2 == 1 {
				role, label = "assistant", "答："
			}
			if m.Role != role || strings.TrimSpace(m.Content) == "" {
				return nil, fmt.Errorf("invalid history role")
			}
			b.WriteString(label + m.Content + "\n")
		}
		b.WriteString("问：" + question + "\n答：")
		if err := ValidateNoTaskMarkers(b.String()); err != nil {
			return nil, err
		}
		ids, err := tok.EncodeUnknown(b.String())
		if err != nil {
			return nil, err
		}
		if len(ids)+1 <= context {
			return append([]int{tokenizer.BOS}, ids...), nil
		}
		if len(history) == 0 {
			return nil, fmt.Errorf("question and persona exceed the %d-token context", context)
		}
		history = history[2:]
	}
}

// Reply 没有主题检测、答案查表、置信度门限或兜底话术，所有字由模型采样。
func Reply(m *model.GPT, tok *tokenizer.Tokenizer, p Persona, history []Message, question string, count int, temp float64, seed int64) (string, error) {
	return ReplyRaw(m, tok, p, history, question, count, temp, seed, false)
}

func ReplyRaw(m *model.GPT, tok *tokenizer.Tokenizer, p Persona, history []Message, question string, count int, temp float64, seed int64, greedy bool) (string, error) {
	return ReplyStatus(m, tok, p, history, question, count, temp, seed, greedy, nil)
}

func ReplyStatus(m *model.GPT, tok *tokenizer.Tokenizer, p Persona, history []Message, question string, count int, temp float64, seed int64, greedy bool, status *generate.DecodeStatus) (string, error) {
	text, err := ReplyRawStatus(m, tok, p, history, question, count, temp, seed, greedy, status)
	return strings.TrimSpace(text), err
}

func ReplyRawStatus(m *model.GPT, tok *tokenizer.Tokenizer, p Persona, history []Message, question string, count int, temp float64, seed int64, greedy bool, status *generate.DecodeStatus) (string, error) {
	if tok.Size() != m.Config.VocabSize {
		return "", fmt.Errorf("tokenizer/model mismatch")
	}
	if count < 1 || count >= m.Config.Context || !autograd.Finite(temp) || temp <= 0 {
		return "", fmt.Errorf("chat requires 0<tokens<context and finite temperature>0")
	}
	stop, ok := tok.SingleRuneID('\n')
	if !ok {
		return "", fmt.Errorf("checkpoint is not a dialog model: newline token missing")
	}
	// 给整段回答留出空间，生成时不会把角色和本轮问题挤出窗口。
	prefix, err := ChatPrompt(tok, p, history, question, m.Config.Context-count)
	if err != nil {
		return "", err
	}
	ids, err := generate.DecodeWithTokenizer(m, prefix, count, temp, seed, stop, greedy, status, tok)
	if err != nil {
		return "", err
	}
	return tok.DecodeStrict(ids[len(prefix):])
}
