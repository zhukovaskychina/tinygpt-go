package data

import (
	"fmt"
	"strings"
	"tinygpt/internal/generate"
)

func ParseReasonAnswer(text string) (string, error) {
	if strings.ContainsAny(text, "\r\n") || !strings.HasPrefix(text, "推导：") || strings.Count(text, "推导：") != 1 || strings.Count(text, "；答案：") != 1 || strings.Count(text, "答案：") != 1 {
		return "", fmt.Errorf("invalid output fields")
	}
	parts := strings.SplitN(text, "；答案：", 2)
	if strings.TrimSpace(strings.TrimPrefix(parts[0], "推导：")) == "" {
		return "", fmt.Errorf("empty reasoning")
	}
	a := strings.TrimSpace(parts[1])
	if strings.HasSuffix(a, "。") {
		a = strings.TrimSuffix(a, "。")
	} else if strings.HasSuffix(a, ".") {
		a = strings.TrimSuffix(a, ".")
	}
	a = strings.TrimSpace(a)
	if a == "" || strings.ContainsAny(a, "。.；;：:!?！？,， \t") {
		return "", fmt.Errorf("invalid answer field")
	}
	return a, nil
}

// Offline evaluation only. This parses the whole generated answer field;
// it never infers an answer from words elsewhere in the output.
func ParseDirectReasonAnswer(text string) (string, error) {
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

// ParseDecodedReason requires a clean stop before parsing the answer field.
func ParseDecodedReason(text string, status generate.DecodeStatus) (string, error) {
	if status.Reason != "stop" {
		return "", fmt.Errorf("output limit reached without stop token")
	}
	return ParseReasonAnswer(text)
}

// validEquationAnswer 只接受 "x=7" 这种形式：一个小写字母、等号、可选负号、数字。
// 方程答案不能复用 ParseReasonAnswer，因为那里把等号当标点拒绝。
func validEquationAnswer(s string) bool {
	if len(s) < 3 || s[1] != '=' {
		return false
	}
	if s[0] < 'a' || s[0] > 'z' {
		return false
	}
	i := 2
	if s[i] == '-' {
		i++
	}
	if i >= len(s) {
		return false
	}
	for ; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

// ParseEquationAnswer 解析解方程的答案字段，形式固定为 `<变量>=<整数>`。
func ParseEquationAnswer(text string) (string, error) {
	if strings.ContainsAny(text, "\r\n") || !strings.HasPrefix(text, "推导：") ||
		strings.Count(text, "推导：") != 1 || strings.Count(text, "；答案：") != 1 || strings.Count(text, "答案：") != 1 {
		return "", fmt.Errorf("invalid output fields")
	}
	parts := strings.SplitN(text, "；答案：", 2)
	if strings.TrimSpace(strings.TrimPrefix(parts[0], "推导：")) == "" {
		return "", fmt.Errorf("empty reasoning")
	}
	a := strings.TrimSpace(parts[1])
	a = strings.TrimSuffix(a, "。")
	a = strings.TrimSpace(a)
	if !validEquationAnswer(a) {
		return "", fmt.Errorf("invalid equation answer field")
	}
	return a, nil
}

// ParseRawAnswer 接受整段生成文本作为答案（去首尾空白），用于直接作答的任务
// （常识问答、角色回复）。不要求任何前缀字段。
func ParseRawAnswer(text string) (string, error) {
	a := strings.TrimSpace(text)
	if a == "" {
		return "", fmt.Errorf("empty answer")
	}
	return a, nil
}
