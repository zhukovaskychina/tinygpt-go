package main

import "fmt"

// Explicit, checked layer growth preserves the old function at initialization.
// A new residual block is initially identity: attention output/FFN projection=0.
func growOneLayer(source, target *GPT) error {
	want := source.Config
	want.Layers++
	if target.Config != want {
		return fmt.Errorf("growth requires exactly one new layer and identical remaining configuration")
	}
	copyParameterPrefix(source, target)
	added := target.blocks[len(source.blocks)]
	for _, w := range []matrix{added.out, added.proj} {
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
func copyParameterPrefix(source, target *GPT) {
	vector := func(to, from []*Value) {
		for i := range from {
			to[i].Data = from[i].Data
		}
	}
	mat := func(to, from matrix) {
		for i := range from {
			vector(to[i], from[i])
		}
	}
	mat(target.token, source.token)
	mat(target.position, source.position)
	mat(target.head, source.head)
	vector(target.finalGamma, source.finalGamma)
	vector(target.finalBeta, source.finalBeta)
	for i, old := range source.blocks {
		b := target.blocks[i]
		mat(b.q, old.q)
		mat(b.k, old.k)
		mat(b.v, old.v)
		mat(b.out, old.out)
		mat(b.fc, old.fc)
		mat(b.proj, old.proj)
		vector(b.gamma1, old.gamma1)
		vector(b.beta1, old.beta1)
		vector(b.gamma2, old.gamma2)
		vector(b.beta2, old.beta2)
	}
}
