package data

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"tinygpt/internal/tokenizer"
)

// Optional local corpus parity check, never model inference or a quality gate.
// The corpus path is explicit so routine tests do not open held/source data.
func TestBelleSnapshotCandidateActualGoCodec(t *testing.T) {
	dir := os.Getenv("TINYGPT_BELLE_CANDIDATE_DIR")
	if dir == "" {
		t.Skip("set TINYGPT_BELLE_CANDIDATE_DIR for explicit candidate codec verification")
	}
	var vocab struct {
		Vocabulary string `json:"vocabulary"`
	}
	bytes, err := os.ReadFile(filepath.Join(dir, "prospective-vocabulary.json"))
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(bytes, &vocab); err != nil {
		t.Fatal(err)
	}
	tok, err := tokenizer.FromVocabulary(vocab.Vocabulary)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := LoadPersona(os.Getenv("TINYGPT_BELLE_PERSONA"))
	if err != nil {
		t.Fatal(err)
	}
	file, err := os.Open(filepath.Join(dir, "candidates.all-scopes.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	scanner := bufio.NewScanner(file)
	scanner.Buffer(make([]byte, 65536), 1024*1024)
	digest := func(v any) string {
		b, e := json.Marshal(v)
		if e != nil {
			t.Fatal(e)
		}
		h := sha256.Sum256(b)
		return hex.EncodeToString(h[:])
	}
	rows := 0
	for scanner.Scan() {
		var row struct {
			DialogExample
			IDsSHA           string `json:"codec_ids_sha256"`
			MaskSHA          string `json:"codec_mask_sha256"`
			InputTokens      int    `json:"encoded_input_tokens"`
			SupervisedTokens int    `json:"supervised_tokens"`
		}
		if err := json.Unmarshal(scanner.Bytes(), &row); err != nil {
			t.Fatal(err)
		}
		ids, mask, err := EncodeDialog(tok, persona, row.DialogExample)
		if err != nil {
			t.Fatalf("row %d: %v", rows, err)
		}
		ints := make([]int, len(mask))
		supervised := 0
		for i, active := range mask {
			if active {
				ints[i] = 1
				supervised++
			}
		}
		if digest(ids) != row.IDsSHA || digest(ints) != row.MaskSHA || len(ids)-1 != row.InputTokens || row.InputTokens > 2048 || supervised != row.SupervisedTokens {
			t.Fatalf("row %d: actual Go IDs/mask/context differs from prospective corpus receipt", rows)
		}
		decoded := tok.Decode(ids)
		for _, marker := range []string{"【对话】", "【作文】", "【解题】", "【推理】", "【工具】", "【推导】"} {
			if strings.Contains(decoded, marker) {
				t.Fatalf("row %d: actual tokenizer input contains task marker", rows)
			}
		}
		rows++
	}
	if err := scanner.Err(); err != nil {
		t.Fatal(err)
	}
	if rows == 0 {
		t.Fatal("no candidates verified")
	}
	t.Logf("verified_actual_go_codec_rows=%d model_inference=false semantic_approval=false", rows)
}
