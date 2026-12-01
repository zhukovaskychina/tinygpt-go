package pointer

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"tinygpt/internal/autograd"
)

func TestDecode(t *testing.T) {
	got := Decode([]int{0, 1, 2, 0, 1, 0})
	want := []Span{{1, 2}, {4, 4}}
	if len(got) != len(want) || got[0] != want[0] || got[1] != want[1] {
		t.Fatalf("decode %v != %v", got, want)
	}
	if spans := Decode([]int{0, 0}); len(spans) != 0 {
		t.Fatalf("expected no spans, got %v", spans)
	}
}

func TestLoadHeadAndPredict(t *testing.T) {
	f := headFile{
		W1: make([][]float64, Hidden),
		B1: make([]float64, Hidden),
		W2: make([][]float64, Labels),
		B2: make([]float64, Labels),
	}
	for i := range f.W1 {
		f.W1[i] = make([]float64, Input)
	}
	for i := range f.W2 {
		f.W2[i] = make([]float64, Hidden)
	}
	f.W1[0][0] = 1
	f.W1[1][1] = 1
	f.W2[1][0] = 1 // B when h1[0] is positive
	f.W2[2][1] = 1 // I when h1[1] is positive
	data, err := json.Marshal(f)
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "head.json")
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
	h, err := LoadHead(path)
	if err != nil {
		t.Fatal(err)
	}
	hidden := make(autograd.Matrix, 4)
	for i := range hidden {
		hidden[i] = make([]*autograd.Value, Hidden)
		for j := range hidden[i] {
			hidden[i][j] = &autograd.Value{}
		}
	}
	hidden[0][0].Data = 2
	hidden[1][1].Data = 3
	labels, spans, err := h.Predict(hidden, 3, 0, 3)
	if err != nil {
		t.Fatal(err)
	}
	if len(labels) != 3 || labels[0] != 1 || labels[1] != 2 || labels[2] != 0 {
		t.Fatalf("labels %v", labels)
	}
	if len(spans) != 1 || spans[0] != (Span{0, 1}) {
		t.Fatalf("spans %v", spans)
	}
}
