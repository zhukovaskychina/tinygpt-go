package data

import (
	"fmt"
	"strings"
	"unicode/utf8"

	"tinygpt/internal/tokenizer"
)

// BuildChatPrefix uses the trained CLI template and retains every supplied
// message. HTTP performs an explicit budget check instead of trimming history.
func BuildChatPrefix(tok *tokenizer.Tokenizer, p Persona, messages []Message) ([]int, error) {
	if len(messages) == 0 || len(messages)%2 != 1 {
		return nil, fmt.Errorf("messages must end with user after complete turns")
	}
	var b strings.Builder
	b.WriteString(p.Prefix())
	for i, message := range messages {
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
	ids, err := tok.EncodeUnknown(b.String())
	if err != nil {
		return nil, err
	}
	return append([]int{tokenizer.BOS}, ids...), nil
}
