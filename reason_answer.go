package main

import (
	"fmt"
	"strings"
)

// Offline evaluation only. This parses the whole generated answer field;
// it never infers an answer from words elsewhere in the output.
func parseDirectReasonAnswer(text string) (string, error) {
	if strings.ContainsAny(text, "\r\n") || !strings.HasPrefix(text, "答案：") || strings.Count(text, "答案：") != 1 {
		return "", fmt.Errorf("expected one direct answer field")
	}
	answer := strings.TrimPrefix(text, "答案：")
	answer = strings.TrimSuffix(answer, "。")
	if answer == "" || strings.ContainsAny(answer, "。.；;：:!?！？,， \t") {
		return "", fmt.Errorf("invalid direct answer field")
	}
	return answer, nil
}
