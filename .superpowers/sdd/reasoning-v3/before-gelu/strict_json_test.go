package main

import "testing"

func TestStrictJSONPreservesUnicodeAndRejectsLoss(t *testing.T) {
	for _, input := range []string{`{"text":"�𠮷🙂"}`, `{"text":"\ud83d\ude42"}`, `{"a":[{"a":1},{"a":2}]}`, `{"escaped":"\\ud800"}`} {
		if err := validateJSON([]byte(input)); err != nil {
			t.Errorf("%s: %v", input, err)
		}
	}
	for _, input := range []string{`{"text":"\ud800"}`, `{"text":"\udc00"}`, `{"text":"\ud800\u0041"}`, `{"a":1,"\u0061":2}`, `{"a":[{"b":1,"b":2}]}`, `{} {}`, `{"a":`} {
		if err := validateJSON([]byte(input)); err == nil {
			t.Errorf("accepted %s", input)
		}
	}
}
