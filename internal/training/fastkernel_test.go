package training

import (
	"math"
	"testing"
	"tinygpt/internal/model"
)

// TestFastKernelMatchesValuePath 用同一组权重、同一输入，对比 autograd.Value 路径与
// 扁平内核的损失和每个参数梯度。两者数学相同，允许最后几位的浮点差异。
func TestFastKernelMatchesValuePath(t *testing.T) {
	cases := []struct {
		name string
		cfg  model.Config
	}{
		{"relu-absolute", model.Config{VocabSize: 23, Context: 32, Dim: 8, Heads: 2, Layers: 2, Fused: true}},
		{"gelu-absolute", model.Config{VocabSize: 23, Context: 32, Dim: 8, Heads: 2, Layers: 2, Fused: true, GELU: true}},
		{"relu-alibi", model.Config{VocabSize: 23, Context: 32, Dim: 8, Heads: 2, Layers: 2, Fused: true, ALiBi: true}},
	}
	ids := []int{3, 5, 7, 11, 13, 4, 6, 8, 9, 10, 12, 2}
	targets := ids[1:]
	mask := make([]bool, len(targets))
	for i := range mask {
		mask[i] = i >= 4
	}
	weights := make([]float64, len(targets))
	for i := range weights {
		weights[i] = 1
	}
	weights[5] = 3.5
	weights[7] = 0.25

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			ref, err := model.NewGPT(tc.cfg, 11)
			if err != nil {
				t.Fatal(err)
			}
			fast, err := model.NewGPT(tc.cfg, 11)
			if err != nil {
				t.Fatal(err)
			}
			refLoss, err := ref.BackwardWeightedNormalized(ids[:len(ids)-1], targets, mask, weights, 0, true)
			if err != nil {
				t.Fatal(err)
			}
			p := newFlatParams(tc.cfg)
			loadFlat(fast, p)
			g := newFlatParams(tc.cfg)
			zeroFlat(g)
			ws := newFlatWorkspace(tc.cfg, tc.cfg.Context)
			fastLoss, err := ws.forwardBackward(tc.cfg, p, g, ids[:len(ids)-1], targets, mask, weights, 0)
			if err != nil {
				t.Fatal(err)
			}
			writeFlatGrad(fast, g, 1.0)

			if math.Abs(refLoss-fastLoss) > 1e-12*math.Max(1, math.Abs(refLoss)) {
				t.Fatalf("loss differs: value=%v fast=%v", refLoss, fastLoss)
			}
			maxGrad, maxDiff := 0.0, 0.0
			worst := -1
			for i := range ref.Parameters {
				rv, fv := ref.Parameters[i].Grad, fast.Parameters[i].Grad
				if math.Abs(rv) > maxGrad {
					maxGrad = math.Abs(rv)
				}
				if d := math.Abs(rv - fv); d > maxDiff {
					maxDiff = d
					worst = i
				}
			}
			t.Logf("loss value=%.12f fast=%.12f maxGrad=%.6e maxDiff=%.6e at %d", refLoss, fastLoss, maxGrad, maxDiff, worst)
			if maxDiff > 1e-9*math.Max(1, maxGrad) {
				t.Fatalf("gradient mismatch: maxGrad=%g maxDiff=%g (param %d: value=%g fast=%g)",
					maxGrad, maxDiff, worst, ref.Parameters[worst].Grad, fast.Parameters[worst].Grad)
			}
		})
	}
}
