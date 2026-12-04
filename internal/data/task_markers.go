package data

import (
	"fmt"
	"strings"
)

// Only the six historical course markers are metadata. Unknown headings and
// ordinary JSON/protocol punctuation remain byte-for-byte unchanged.
var taskMarkerReplacer = strings.NewReplacer(
	"【对话】", "", "【作文】", "", "【解题】", "",
	"【推理】", "", "【工具】", "", "【推导】", "",
)

func NormalizeModelText(text string) string { return taskMarkerReplacer.Replace(text) }

// Raw, byte-exact protocol entry points reject markers instead of rewriting
// structured input. This does not inspect intent or choose a model/tool.
func ValidateNoTaskMarkers(text string) error {
	if NormalizeModelText(text) != text {
		return fmt.Errorf("task markers are not accepted in current model input")
	}
	return nil
}

func NormalizeMessagesForModel(messages []Message) []Message {
	result := make([]Message, len(messages))
	for i, message := range messages {
		result[i] = Message{Role: message.Role, Content: NormalizeModelText(message.Content)}
	}
	return result
}
