package training

import (
	"math"
	"os"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
)

// Verify that the exact checkpoint used by the capacity contrast is unchanged
// by the identity-initialized extra residual block before training begins.
func TestV4GrowOneLayerPreservesPinnedBaseFunction(t *testing.T) {
	const checkpoint = "out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json"
	base, tok, err := LoadCheckpoint(checkpoint)
	if err != nil {
		t.Fatal(err)
	}
	config := base.Config
	config.Layers++
	grown, err := model.NewGPT(config, 42)
	if err != nil {
		t.Fatal(err)
	}
	if err := model.GrowOneLayer(base, grown); err != nil {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	for _, path := range []string{
		"data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl",
		"data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl",
	} {
		cases, err := data.ReadJSONL[data.ReasonCase](path)
		if err != nil {
			t.Fatal(err)
		}
		if len(cases) == 0 {
			t.Fatalf("empty fixture %s", path)
		}
		prefix, err := data.ChatPrompt(tok, persona, nil, cases[0].Question, config.Context-128)
		if err != nil {
			t.Fatal(err)
		}
		ids, err := tok.Encode("推导：根据已知信息判断；答案：")
		if err != nil {
			t.Fatal(err)
		}
		prefix = append(prefix, ids...)
		if len(prefix) > config.Context {
			t.Fatalf("fixture exceeds context: %d", len(prefix))
		}
		oldLogits, err := base.Forward(&autograd.Tape{}, prefix)
		if err != nil {
			t.Fatal(err)
		}
		grownLogits, err := grown.Forward(&autograd.Tape{}, prefix)
		if err != nil {
			t.Fatal(err)
		}
		if len(oldLogits) != len(grownLogits) {
			t.Fatalf("sequence shape changed for %s", path)
		}
		for pos := range oldLogits {
			for id := range oldLogits[pos] {
				if delta := math.Abs(oldLogits[pos][id].Data - grownLogits[pos][id].Data); delta > 1e-12 {
					t.Fatalf("identity growth changed logits for %s pos=%d id=%d by %g", path, pos, id, delta)
				}
			}
		}
	}
	if _, err := os.Stat(checkpoint); err != nil {
		t.Fatal(err)
	}
}
