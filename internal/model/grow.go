package model

import (
	"tinygpt/internal/autograd"
)

import "fmt"

// Explicit, checked layer growth preserves the old function at initialization.
// A new residual Block is initially identity: attention output/FFN projection=0.
func GrowOneLayer(source, target *GPT) error {
	want := source.Config
	want.Layers++
	if target.Config != want {
		return fmt.Errorf("growth requires exactly one new layer and identical remaining configuration")
	}
	CopyParameterPrefix(source, target)
	added := target.Blocks[len(source.Blocks)]
	for _, w := range []autograd.Matrix{added.Out, added.Proj} {
		for _, row := range w {
			for _, p := range row {
				p.Data = 0
			}
		}
	}
	return nil
}

// Callers first validate shapes. Extra token rows/head columns or one extra
// layer stay independently initialized; old parameter IDs are never re-used.
func CopyParameterPrefix(source, target *GPT) {
	vector := func(to, from []*autograd.Value) {
		for i := range from {
			to[i].Data = from[i].Data
		}
	}
	mat := func(to, from autograd.Matrix) {
		for i := range from {
			vector(to[i], from[i])
		}
	}
	mat(target.Token, source.Token)
	mat(target.Position, source.Position)
	mat(target.Head, source.Head)
	vector(target.FinalGamma, source.FinalGamma)
	vector(target.FinalBeta, source.FinalBeta)
	for i, old := range source.Blocks {
		b := target.Blocks[i]
		mat(b.Q, old.Q)
		mat(b.K, old.K)
		mat(b.V, old.V)
		mat(b.Out, old.Out)
		mat(b.FC, old.FC)
		mat(b.Proj, old.Proj)
		vector(b.Gamma1, old.Gamma1)
		vector(b.Beta1, old.Beta1)
		vector(b.Gamma2, old.Gamma2)
		vector(b.Beta2, old.Beta2)
	}
}
