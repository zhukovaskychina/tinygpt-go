package generate

import (
	"math"
	"testing"
)

func TestRepetitionPenaltyScalesGeneratedTokens(t *testing.T) {
	logits := []float64{0, 4, -2, 1}
	Penalty{Repetition: 2, Window: 64}.apply(logits, []int{1, 2})
	if logits[1] != 2 {
		t.Fatalf("positive logit = %v, want 2", logits[1])
	}
	if logits[2] != -4 {
		t.Fatalf("negative logit = %v, want -4", logits[2])
	}
	if logits[3] != 1 {
		t.Fatalf("unseen logit = %v, want 1", logits[3])
	}
}

func TestRepetitionPenaltyHonorsWindow(t *testing.T) {
	logits := []float64{0, 4, 4}
	Penalty{Repetition: 2, Window: 1}.apply(logits, []int{1, 2})
	if logits[1] != 4 {
		t.Fatalf("token outside window = %v, want 4", logits[1])
	}
	if logits[2] != 2 {
		t.Fatalf("token inside window = %v, want 2", logits[2])
	}
}

func TestNoRepeatNGramBansFollowingToken(t *testing.T) {
	logits := []float64{0, 1, 1, 1, 5, 1, 1}
	Penalty{NoRepeatN: 4}.apply(logits, []int{1, 2, 3, 4, 5, 1, 2, 3})
	if !math.IsInf(logits[4], -1) {
		t.Fatalf("repeated 4-gram tail left logit %v, want -Inf", logits[4])
	}
}

func TestNoRepeatNGramNeedsAFullPriorGram(t *testing.T) {
	logits := []float64{0, 1, 1, 1}
	Penalty{NoRepeatN: 4}.apply(logits, []int{1, 2, 3})
	for id := 1; id < len(logits); id++ {
		if math.IsInf(logits[id], -1) {
			t.Fatalf("no completed 4-gram exists, token %d was banned", id)
		}
	}
}
