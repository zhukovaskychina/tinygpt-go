package training

import (
	"testing"

	"tinygpt/internal/model"
)

// benchmarkSetup 构造一条接近真实推理样本长度的序列（约 80 token），
// 用完整推理配置，供 CPU profile 定位热点。
func benchmarkSetup(b *testing.B, dim, seq int) (*flatParams, *flatParams, *flatWorkspace, []int, []int, []bool, []float64) {
	b.Helper()
	cfg := model.Config{VocabSize: 649, Context: 4096, Dim: dim, Heads: 4, Layers: 3, Fused: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		b.Fatal(err)
	}
	p := newFlatParams(cfg)
	loadFlat(m, p)
	g := newFlatParams(cfg)
	zeroFlat(g)
	ws := newFlatWorkspace(cfg, seq)

	ids := make([]int, seq)
	for i := range ids {
		ids[i] = 2 + (i*7)%600
	}
	targets := make([]int, seq)
	for i := range targets {
		targets[i] = 2 + (i*11+3)%600
	}
	mask := make([]bool, seq)
	for i := seq - 6; i < seq; i++ {
		mask[i] = true
	}
	weights := make([]float64, seq)
	for i := range weights {
		weights[i] = 1
	}
	return p, g, ws, ids, targets, mask, weights
}

func runBench(b *testing.B, dim, seq int) {
	p, g, ws, ids, targets, mask, weights := benchmarkSetup(b, dim, seq)
	cfg := model.Config{VocabSize: 649, Context: 4096, Dim: dim, Heads: 4, Layers: 3, Fused: true}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if _, err := ws.forwardBackward(cfg, p, g, ids, targets, mask, weights, 0); err != nil {
			b.Fatal(err)
		}
	}
}

func BenchmarkFwdBwdDim64Seq80(b *testing.B)  { runBench(b, 64, 80) }
func BenchmarkFwdBwdDim128Seq80(b *testing.B) { runBench(b, 128, 80) }
func BenchmarkFwdBwdDim64Seq240(b *testing.B) { runBench(b, 64, 240) }

// benchmarkGradients 度量一个完整 batch（8 条）的梯度计算，包含
// loadFlat 复制权重、8 个 worker 并行反传、梯度求和与写回。
func BenchmarkGradientsDim64Batch8(b *testing.B) {
	cfg := model.Config{VocabSize: 649, Context: 4096, Dim: 64, Heads: 4, Layers: 3, Fused: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		b.Fatal(err)
	}
	tr, err := NewFastBatchTrainer(m, 8, 80)
	if err != nil {
		b.Fatal(err)
	}
	examples := make([]Example, 8)
	for k := range examples {
		ids := make([]int, 80)
		for i := range ids {
			ids[i] = 2 + (i*7+k)%600
		}
		mask := make([]bool, 80)
		for i := 74; i < 80; i++ {
			mask[i] = true
		}
		examples[k] = Example{IDs: ids, Mask: mask}
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if _, err := tr.Gradients(examples); err != nil {
			b.Fatal(err)
		}
	}
}

// benchmarkGradientsCtx 用较小的 Context 模拟"去掉未使用的位置嵌入"后的开销。
func benchmarkGradientsCtx(b *testing.B, ctxLen int) {
	cfg := model.Config{VocabSize: 649, Context: ctxLen, Dim: 64, Heads: 4, Layers: 3, Fused: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		b.Fatal(err)
	}
	tr, err := NewFastBatchTrainer(m, 8, 80)
	if err != nil {
		b.Fatal(err)
	}
	examples := make([]Example, 8)
	for k := range examples {
		ids := make([]int, 80)
		for i := range ids {
			ids[i] = 2 + (i*7+k)%600
		}
		mask := make([]bool, 80)
		for i := 74; i < 80; i++ {
			mask[i] = true
		}
		examples[k] = Example{IDs: ids, Mask: mask}
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if _, err := tr.Gradients(examples); err != nil {
			b.Fatal(err)
		}
	}
}

func BenchmarkGradientsCtx4096(b *testing.B) { benchmarkGradientsCtx(b, 4096) }
func BenchmarkGradientsCtx128(b *testing.B)  { benchmarkGradientsCtx(b, 128) }

func linearBwdNoBranch(x, dy, w []float64, dx, dw []float64, t, in, out int) {
	for p := 0; p < t; p++ {
		xr := x[p*in : (p+1)*in]
		dyr := dy[p*out : (p+1)*out]
		dxr := dx[p*in : (p+1)*in]
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			dwr := dw[i*out : (i+1)*out]
			xi := xr[i]
			acc := 0.0
			for j := 0; j < out; j++ {
				g := dyr[j]
				acc += g * wr[j]
				dwr[j] += xi * g
			}
			dxr[i] += acc
		}
	}
}

// linearBwdTiled 把 dW 的累加改成 i 外层、j 分块、p 内层，避免每个 token
// 都把整个 dW 读改写一遍。
func linearBwdTiled(x, dy, w []float64, dx, dw []float64, t, in, out int) {
	const block = 16
	acc := make([]float64, block)
	for i := 0; i < in; i++ {
		for j0 := 0; j0 < out; j0 += block {
			j1 := j0 + block
			if j1 > out {
				j1 = out
			}
			wb := acc[:j1-j0]
			for j := range wb {
				wb[j] = 0
			}
			for p := 0; p < t; p++ {
				xi := x[p*in+i]
				if xi == 0 {
					continue
				}
				dyr := dy[p*out+j0 : p*out+j1]
				for j := range wb {
					wb[j] += xi * dyr[j]
				}
			}
			dwr := dw[i*out+j0 : i*out+j1]
			for j := range wb {
				dwr[j] += wb[j]
			}
		}
	}
	for p := 0; p < t; p++ {
		xr := dx[p*in : (p+1)*in]
		dyr := dy[p*out : (p+1)*out]
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			s := 0.0
			for j := 0; j < out; j++ {
				s += dyr[j] * wr[j]
			}
			xr[i] += s
		}
	}
}

func benchLinear(b *testing.B, fn func(x, dy, w, dx, dw []float64, t, in, out int), t, in, out int) {
	x := make([]float64, t*in)
	dy := make([]float64, t*out)
	w := make([]float64, in*out)
	dx := make([]float64, t*in)
	dw := make([]float64, in*out)
	for i := range x {
		x[i] = float64(i%7) * 0.1
	}
	for i := range dy {
		dy[i] = float64(i%5) * 0.1
	}
	for i := range w {
		w[i] = float64(i%3) * 0.1
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		fn(x, dy, w, dx, dw, t, in, out)
	}
}

func BenchmarkLinearBwdFcCurrent(b *testing.B)  { benchLinear(b, linearBwd, 80, 64, 256) }
func BenchmarkLinearBwdFcNoBranch(b *testing.B) { benchLinear(b, linearBwdNoBranch, 80, 64, 256) }
func BenchmarkLinearBwdFcTiled(b *testing.B)    { benchLinear(b, linearBwdTiled, 80, 64, 256) }

func benchmarkGradientsWorkers(b *testing.B, workers int) {
	cfg := model.Config{VocabSize: 649, Context: 4096, Dim: 64, Heads: 4, Layers: 3, Fused: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		b.Fatal(err)
	}
	tr, err := NewFastBatchTrainer(m, workers, 80)
	if err != nil {
		b.Fatal(err)
	}
	examples := make([]Example, 8)
	for k := range examples {
		ids := make([]int, 80)
		for i := range ids {
			ids[i] = 2 + (i*7+k)%600
		}
		mask := make([]bool, 80)
		for i := 74; i < 80; i++ {
			mask[i] = true
		}
		examples[k] = Example{IDs: ids, Mask: mask}
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if _, err := tr.Gradients(examples); err != nil {
			b.Fatal(err)
		}
	}
}

func BenchmarkGradientsW2(b *testing.B) { benchmarkGradientsWorkers(b, 2) }
func BenchmarkGradientsW4(b *testing.B) { benchmarkGradientsWorkers(b, 4) }
func BenchmarkGradientsW8(b *testing.B) { benchmarkGradientsWorkers(b, 8) }

// linearBwd2 每次处理两个 token，把 dW 的读改写次数减半。
func linearBwd2(x, dy, w []float64, dx, dw []float64, t, in, out int) {
	p := 0
	for ; p+1 < t; p += 2 {
		x0 := x[p*in : (p+1)*in]
		x1 := x[(p+1)*in : (p+2)*in]
		d0 := dy[p*out : (p+1)*out]
		d1 := dy[(p+1)*out : (p+2)*out]
		r0 := dx[p*in : (p+1)*in]
		r1 := dx[(p+1)*in : (p+2)*in]
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			dwr := dw[i*out : (i+1)*out]
			a0, a1 := x0[i], x1[i]
			acc0, acc1 := 0.0, 0.0
			for j := 0; j < out; j++ {
				g0, g1 := d0[j], d1[j]
				acc0 += g0 * wr[j]
				acc1 += g1 * wr[j]
				dwr[j] += a0*g0 + a1*g1
			}
			r0[i] += acc0
			r1[i] += acc1
		}
	}
	for ; p < t; p++ {
		xr := x[p*in : (p+1)*in]
		dyr := dy[p*out : (p+1)*out]
		dxr := dx[p*in : (p+1)*in]
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			dwr := dw[i*out : (i+1)*out]
			xi := xr[i]
			acc := 0.0
			for j := 0; j < out; j++ {
				g := dyr[j]
				acc += g * wr[j]
				dwr[j] += xi * g
			}
			dxr[i] += acc
		}
	}
}

func BenchmarkLinearBwdFcUnroll2(b *testing.B)  { benchLinear(b, linearBwd2, 80, 64, 256) }
func BenchmarkLinearBwdQkvCurrent(b *testing.B) { benchLinear(b, linearBwd, 80, 64, 64) }
func BenchmarkLinearBwdQkvUnroll2(b *testing.B) { benchLinear(b, linearBwd2, 80, 64, 64) }

func linearFwd2(x, w, y []float64, t, in, out int) {
	p := 0
	for ; p+1 < t; p += 2 {
		x0 := x[p*in : (p+1)*in]
		x1 := x[(p+1)*in : (p+2)*in]
		y0 := y[p*out : (p+1)*out]
		y1 := y[(p+1)*out : (p+2)*out]
		for j := 0; j < out; j++ {
			y0[j], y1[j] = 0, 0
		}
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			a0, a1 := x0[i], x1[i]
			for j := 0; j < out; j++ {
				wv := wr[j]
				y0[j] += a0 * wv
				y1[j] += a1 * wv
			}
		}
	}
	for ; p < t; p++ {
		yr := y[p*out : (p+1)*out]
		for j := range yr {
			yr[j] = 0
		}
		xr := x[p*in : (p+1)*in]
		for i := 0; i < in; i++ {
			xi := xr[i]
			wr := w[i*out : (i+1)*out]
			for j := 0; j < out; j++ {
				yr[j] += xi * wr[j]
			}
		}
	}
}

func benchFwd(b *testing.B, fn func(x, w, y []float64, t, in, out int), t, in, out int) {
	x := make([]float64, t*in)
	w := make([]float64, in*out)
	y := make([]float64, t*out)
	for i := range x {
		x[i] = float64(i%7) * 0.1
	}
	for i := range w {
		w[i] = float64(i%3) * 0.1
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		fn(x, w, y, t, in, out)
	}
}

func BenchmarkLinearFwdFcCurrent(b *testing.B) { benchFwd(b, linearFwd, 80, 64, 256) }
func BenchmarkLinearFwdFcUnroll2(b *testing.B) { benchFwd(b, linearFwd2, 80, 64, 256) }
func BenchmarkLinearBwdQkvTiled(b *testing.B)  { benchLinear(b, linearBwdTiled, 80, 64, 64) }

func linearBwd4(x, dy, w []float64, dx, dw []float64, t, in, out int) {
	groups := t / 4
	for g := 0; g < groups; g++ {
		p := g * 4
		x0 := x[p*in : (p+1)*in]
		x1 := x[(p+1)*in : (p+2)*in]
		x2 := x[(p+2)*in : (p+3)*in]
		x3 := x[(p+3)*in : (p+4)*in]
		d0 := dy[p*out : (p+1)*out]
		d1 := dy[(p+1)*out : (p+2)*out]
		d2 := dy[(p+2)*out : (p+3)*out]
		d3 := dy[(p+3)*out : (p+4)*out]
		r0 := dx[p*in : (p+1)*in]
		r1 := dx[(p+1)*in : (p+2)*in]
		r2 := dx[(p+2)*in : (p+3)*in]
		r3 := dx[(p+3)*in : (p+4)*in]
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			dwr := dw[i*out : (i+1)*out]
			a0, a1, a2, a3 := x0[i], x1[i], x2[i], x3[i]
			acc0, acc1, acc2, acc3 := 0.0, 0.0, 0.0, 0.0
			for j := 0; j < out; j++ {
				g0, g1, g2, g3 := d0[j], d1[j], d2[j], d3[j]
				wv := wr[j]
				acc0 += g0 * wv
				acc1 += g1 * wv
				acc2 += g2 * wv
				acc3 += g3 * wv
				dwr[j] += a0*g0 + a1*g1 + a2*g2 + a3*g3
			}
			r0[i] += acc0
			r1[i] += acc1
			r2[i] += acc2
			r3[i] += acc3
		}
	}
	for p := groups * 4; p < t; p++ {
		xr := x[p*in : (p+1)*in]
		dyr := dy[p*out : (p+1)*out]
		dxr := dx[p*in : (p+1)*in]
		for i := 0; i < in; i++ {
			wr := w[i*out : (i+1)*out]
			dwr := dw[i*out : (i+1)*out]
			xi := xr[i]
			acc := 0.0
			for j := 0; j < out; j++ {
				g := dyr[j]
				acc += g * wr[j]
				dwr[j] += xi * g
			}
			dxr[i] += acc
		}
	}
}

func BenchmarkLinearBwdFcUnroll4(b *testing.B)  { benchLinear(b, linearBwd4, 80, 64, 256) }
func BenchmarkLinearBwdQkvUnroll4(b *testing.B) { benchLinear(b, linearBwd4, 80, 64, 64) }
