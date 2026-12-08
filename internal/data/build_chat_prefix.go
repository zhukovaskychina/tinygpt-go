package data

import (
	"fmt"
	"strings"
	"unicode/utf8"

	"tinygpt/internal/tokenizer"
)

// BuildChatPersonaPrefix returns the stable prefix shared by every chat request.
func BuildChatPersonaPrefix(tok *tokenizer.Tokenizer, p Persona) ([]int, error) {
	ids, err := tok.EncodeUnknown(NormalizeModelText(p.Prefix()))
	if err != nil {
		return nil, err
	}
	return append([]int{tokenizer.BOS}, ids...), nil
}

// BuildChatPrefix uses the trained CLI template and retains every supplied
// message. HTTP performs an explicit budget check instead of trimming history.
func BuildChatPrefix(tok *tokenizer.Tokenizer, p Persona, messages []Message) ([]int, error) {
	if len(messages) == 0 || len(messages)%2 != 1 {
		return nil, fmt.Errorf("messages must end with user after complete turns")
	}
	var b strings.Builder
	b.WriteString(NormalizeModelText(p.Prefix()))
	for i, message := range NormalizeMessagesForModel(messages) {
		role, label := "user", "问："
		if i%2 == 1 {
			role, label = "assistant", "答："
		}
		if message.Role != role || strings.TrimSpace(message.Content) == "" || !utf8.ValidString(message.Content) {
			return nil, fmt.Errorf("invalid message %d", i)
		}
		b.WriteString(label)
		b.WriteString(message.Content)
		b.WriteByte('\n')
	}
	b.WriteString("答：")
	if err := ValidateNoTaskMarkers(b.String()); err != nil {
		return nil, err
	}
	ids, err := tok.EncodeUnknown(b.String())
	if err != nil {
		return nil, err
	}
	return append([]int{tokenizer.BOS}, ids...), nil
}
