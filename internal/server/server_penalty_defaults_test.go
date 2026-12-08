package server

import "testing"

func TestChatRequestEnablesDecodingGuards(t *testing.T) {
	payload := []byte(`{"model":"tinygpt-rabbit","messages":[{"role":"user","content":"请写一篇作文。"}]}`)
	request, problem := parseServerRequest(payload)
	if problem != nil {
		t.Fatalf("parse failed: %+v", problem)
	}
	options := request.options
	if options.RepetitionPenalty != 1.3 || options.NoRepeatNGram != 4 || options.PenaltyWindow != 64 {
		t.Fatalf("decoding guards = (%v, %d, %d), want (1.3, 4, 64)",
			options.RepetitionPenalty, options.NoRepeatNGram, options.PenaltyWindow)
	}
}
