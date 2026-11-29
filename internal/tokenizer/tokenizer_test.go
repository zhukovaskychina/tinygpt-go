package tokenizer

import "testing"

func TestTokenizerUsesRunesAndPreservesRepeatedTokens(t *testing.T) {
	tok := NewTokenizer("我爱🙂")
	ids, err := tok.Encode("我我爱🙂")
	if err != nil || len(ids) != 4 || ids[0] != ids[1] {
		t.Fatalf("ids=%v err=%v", ids, err)
	}
	if got := tok.Decode(append([]int{BOS}, append(ids, EOS)...)); got != "我我爱🙂" {
		t.Fatalf("decoded %q", got)
	}
	if _, err := tok.Encode("未"); err == nil {
		t.Fatal("unknown rune must return an error")
	}
}
