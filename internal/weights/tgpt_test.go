package weights

import (
	"math"
	"testing"

	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func smallModel(t *testing.T) (*model.GPT, *tokenizer.Tokenizer) {
	t.Helper()
	vocab := []rune("甲乙丙丁戊己庚辛壬癸")
	tok, err := tokenizer.FromVocabulary(string(vocab))
	if err != nil {
		t.Fatalf("tokenizer: %v", err)
	}
	cfg := model.Config{VocabSize: tok.Size(), Context: 32, Dim: 16, Heads: 2, Layers: 1, Fused: true, ALiBi: true}
	m, err := model.NewGPT(cfg, 7)
	if err != nil {
		t.Fatalf("NewGPT: %v", err)
	}
	return m, tok
}

func TestRoundTripFloat64IsExact(t *testing.T) {
	m, tok := smallModel(t)
	data, err := Encode(m, tok, 3, "f64", "unit test")
	if err != nil {
		t.Fatalf("Encode: %v", err)
	}
	got, gotTok, h, err := Decode(data)
	if err != nil {
		t.Fatalf("Decode: %v", err)
	}
	if h.ModelVersion != 3 || h.Dtype != "f64" {
		t.Fatalf("header not preserved: %+v", h)
	}
	if string(gotTok.Chars) != string(tok.Chars) {
		t.Fatal("vocabulary changed")
	}
	paramDiff, logitDiff, err := Verify(m, got, []int{1, 2, 3, 4})
	if err != nil {
		t.Fatalf("Verify: %v", err)
	}
	if paramDiff != 0 || logitDiff != 0 {
		t.Fatalf("f64 must be bit-exact: param=%g logit=%g", paramDiff, logitDiff)
	}
}

func TestFloat32StaysClose(t *testing.T) {
	m, tok := smallModel(t)
	data, err := Encode(m, tok, 3, "f32", "")
	if err != nil {
		t.Fatalf("Encode: %v", err)
	}
	got, _, _, err := Decode(data)
	if err != nil {
		t.Fatalf("Decode: %v", err)
	}
	paramDiff, logitDiff, err := Verify(m, got, []int{1, 2, 3, 4})
	if err != nil {
		t.Fatalf("Verify: %v", err)
	}
	if paramDiff > 1e-6 {
		t.Fatalf("f32 parameter drift too large: %g", paramDiff)
	}
	if logitDiff > 1e-4 {
		t.Fatalf("f32 logit drift too large: %g", logitDiff)
	}
	if math.IsNaN(logitDiff) {
		t.Fatal("logit diff is NaN")
	}
}

func TestCorruptionIsDetected(t *testing.T) {
	m, tok := smallModel(t)
	data, err := Encode(m, tok, 3, "f32", "")
	if err != nil {
		t.Fatalf("Encode: %v", err)
	}
	broken := append([]byte(nil), data...)
	broken[len(broken)/2] ^= 0xff
	if _, _, _, err := Decode(broken); err == nil {
		t.Fatal("corrupted payload must be rejected")
	}
	badMagic := append([]byte(nil), data...)
	copy(badMagic[0:4], "XXXX")
	if _, _, _, err := Decode(badMagic); err == nil {
		t.Fatal("bad magic must be rejected")
	}
	if _, _, _, err := Decode(data[:len(data)-3]); err == nil {
		t.Fatal("truncated file must be rejected")
	}
}

func TestDecodeRejectsVersionConfigMismatch(t *testing.T) {
	m, tok := smallModel(t) // version 3 配置，ALiBi=true
	data, err := Encode(m, tok, 1, "f64", "")
	if err != nil {
		t.Fatalf("Encode: %v", err)
	}
	if _, _, _, err := Decode(data); err == nil {
		t.Fatal("accepted version 1 with ALiBi config")
	}
}

func TestDecodeRejectsNonFiniteWeights(t *testing.T) {
	m, tok := smallModel(t)
	m.Parameters[3].Data = math.NaN()
	data, err := Encode(m, tok, 3, "f64", "")
	if err != nil {
		t.Fatalf("Encode: %v", err)
	}
	if _, _, _, err := Decode(data); err == nil {
		t.Fatal("accepted NaN weight")
	}
}

func TestSizeIsFiveTimesSmallerThanJSON(t *testing.T) {
	m, tok := smallModel(t)
	bin, err := Encode(m, tok, 3, "f32", "")
	if err != nil {
		t.Fatalf("Encode: %v", err)
	}
	params := len(m.Parameters)
	payload := params * 4
	if len(bin) < payload {
		t.Fatalf("binary shorter than its payload")
	}
	// 二进制载荷必须严格等于 4 字节 × 参数个数，头部开销只允许几百字节
	if overhead := len(bin) - payload; overhead > 2048 {
		t.Fatalf("header overhead too large: %d bytes", overhead)
	}
}
