package training

import (
	"fmt"
	"math"
	"sync"
	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
)

// fastkernel 是训练专用的扁平缓冲区前向/反向实现。
//
// 教学路径（autograd.go / fused.go）给每个元素分配一个 *autograd.Value，反向时沿指针
// 遍历整张图。数学正确，但每次乘加都要解引用两个分散的堆对象，训练吞吐被内存
// 访问限制住。这里把全部激活和梯度放进连续的 []float64，循环按行主序排好，代价
// 是不再记录计算图；因此只用于训练，推理与教学仍走原路径。
//
// 数值约定与 fused 路径相同：float64、LayerNorm eps 1e-5、注意力缩放
// 1/sqrt(head width)、因果掩码、线性层无 bias。逐项等价性由 fastkernel_test.go
// 与 autograd.Value 路径对照校验。

type flatParams struct {
	tok  []float64
	pos  []float64
	fg   []float64
	fb   []float64
	head []float64
	l    []flatLayerParams
}

type flatLayerParams struct {
	q, k, v, out   []float64
	fc, proj       []float64
	g1, b1, g2, b2 []float64
}

func newFlatParams(cfg model.Config) *flatParams {
	d, f := cfg.Dim, 4*cfg.Dim
	p := &flatParams{
		tok:  make([]float64, cfg.VocabSize*d),
		pos:  make([]float64, cfg.Context*d),
		fg:   make([]float64, d),
		fb:   make([]float64, d),
		head: make([]float64, d*cfg.VocabSize),
	}
	for i := 0; i < cfg.Layers; i++ {
		p.l = append(p.l, flatLayerParams{
			q: make([]float64, d*d), k: make([]float64, d*d), v: make([]float64, d*d), out: make([]float64, d*d),
			fc: make([]float64, d*f), proj: make([]float64, f*d),
			g1: make([]float64, d), b1: make([]float64, d), g2: make([]float64, d), b2: make([]float64, d),
		})
	}
	return p
}

func zeroAll(slices ...[]float64) {
	for _, s := range slices {
		for i := range s {
			s[i] = 0
		}
	}
}

func zeroFlat(p *flatParams) {
	zeroAll(p.tok, p.pos, p.fg, p.fb, p.head)
	for i := range p.l {
		l := &p.l[i]
		zeroAll(l.q, l.k, l.v, l.out, l.fc, l.proj, l.g1, l.b1, l.g2, l.b2)
	}
}

func addAll(dst, src []float64) {
	for i := range dst {
		dst[i] += src[i]
	}
}

func addFlatInto(dst, src *flatParams) {
	addAll(dst.tok, src.tok)
	if dst.pos != nil {
		addAll(dst.pos, src.pos)
	}
	addAll(dst.fg, src.fg)
	addAll(dst.fb, src.fb)
	addAll(dst.head, src.head)
	for i := range dst.l {
		a, b := &dst.l[i], &src.l[i]
		addAll(a.q, b.q)
		addAll(a.k, b.k)
		addAll(a.v, b.v)
		addAll(a.out, b.out)
		addAll(a.fc, b.fc)
		addAll(a.proj, b.proj)
		addAll(a.g1, b.g1)
		addAll(a.b1, b.b1)
		addAll(a.g2, b.g2)
		addAll(a.b2, b.b2)
	}
}

func loadFlat(m *model.GPT, p *flatParams) {
	c := m.Config
	d, f := c.Dim, 4*c.Dim
	for i := 0; i < c.VocabSize; i++ {
		for j := 0; j < d; j++ {
			p.tok[i*d+j] = m.Token[i][j].Data
		}
	}
	if !c.ALiBi {
		for i := 0; i < c.Context; i++ {
			for j := 0; j < d; j++ {
				p.pos[i*d+j] = m.Position[i][j].Data
			}
		}
	}
	for i := 0; i < d; i++ {
		p.fg[i] = m.FinalGamma[i].Data
		p.fb[i] = m.FinalBeta[i].Data
	}
	for i := 0; i < d; i++ {
		for j := 0; j < c.VocabSize; j++ {
			p.head[i*c.VocabSize+j] = m.Head[i][j].Data
		}
	}
	for li := range m.Blocks {
		b := &m.Blocks[li]
		fl := &p.l[li]
		copyMat(fl.q, b.Q, d, d)
		copyMat(fl.k, b.K, d, d)
		copyMat(fl.v, b.V, d, d)
		copyMat(fl.out, b.Out, d, d)
		copyMat(fl.fc, b.FC, d, f)
		copyMat(fl.proj, b.Proj, f, d)
		copyVec(fl.g1, b.Gamma1)
		copyVec(fl.b1, b.Beta1)
		copyVec(fl.g2, b.Gamma2)
		copyVec(fl.b2, b.Beta2)
	}
}

func copyMat(dst []float64, src autograd.Matrix, rows, cols int) {
	for i := 0; i < rows; i++ {
		for j := 0; j < cols; j++ {
			dst[i*cols+j] = src[i][j].Data
		}
	}
}

func copyVec(dst []float64, src []*autograd.Value) {
	for i := range src {
		dst[i] = src[i].Data
	}
}

// writeFlatGrad 把扁平梯度写回 *autograd.Value.Grad，scale 用于 batch 平均。
func writeFlatGrad(m *model.GPT, g *flatParams, scale float64) {
	c := m.Config
	d, f := c.Dim, 4*c.Dim
	for i := 0; i < c.VocabSize; i++ {
		for j := 0; j < d; j++ {
			m.Token[i][j].Grad = g.tok[i*d+j] * scale
		}
	}
	if !c.ALiBi {
		for i := 0; i < c.Context; i++ {
			for j := 0; j < d; j++ {
				m.Position[i][j].Grad = g.pos[i*d+j] * scale
			}
		}
	}
	for i := 0; i < d; i++ {
		m.FinalGamma[i].Grad = g.fg[i] * scale
		m.FinalBeta[i].Grad = g.fb[i] * scale
	}
	for i := 0; i < d; i++ {
		for j := 0; j < c.VocabSize; j++ {
			m.Head[i][j].Grad = g.head[i*c.VocabSize+j] * scale
		}
	}
	for li := range m.Blocks {
		b := &m.Blocks[li]
		fl := &g.l[li]
		writeMat(b.Q, fl.q, d, d, scale)
		writeMat(b.K, fl.k, d, d, scale)
		writeMat(b.V, fl.v, d, d, scale)
		writeMat(b.Out, fl.out, d, d, scale)
		writeMat(b.FC, fl.fc, d, f, scale)
		writeMat(b.Proj, fl.proj, f, d, scale)
		writeVec(b.Gamma1, fl.g1, scale)
		writeVec(b.Beta1, fl.b1, scale)
		writeVec(b.Gamma2, fl.g2, scale)
		writeVec(b.Beta2, fl.b2, scale)
	}
}

func writeMat(dst autograd.Matrix, src []float64, rows, cols int, scale float64) {
	for i := 0; i < rows; i++ {
		for j := 0; j < cols; j++ {
			dst[i][j].Grad = src[i*cols+j] * scale
		}
	}
}

func writeVec(dst []*autograd.Value, src []float64, scale float64) {
	for i := range dst {
		dst[i].Grad = src[i] * scale
	}
}

// flatWorkspace 保存一条序列逐层的激活与反向缓冲区。按最长序列一次性分配，
// 之后逐条复用，训练热路径上不再申请内存。
type flatWorkspace struct {
	t, d, f, heads int

	x     []float64
	xhat1 [][]float64
	inv1  [][]float64
	ln1   [][]float64
	q     [][]float64
	k     [][]float64
	v     [][]float64
	attn  [][]float64
	probs [][]float64
	xhat2 [][]float64
	inv2  [][]float64
	ln2   [][]float64
	h     [][]float64
	act   [][]float64

	xhatF []float64
	invF  []float64
	lnF   []float64
	dxh   []float64

	dx     []float64
	dbase  []float64
	dact   []float64
	dln2   []float64
	dln1   []float64
	dln1b  []float64
	dlnout []float64
	dq     []float64
	dk     []float64
	dv     []float64
	dp     []float64
	dlg    []float64
	lg     []float64
}

func newFlatWorkspace(cfg model.Config, maxT int) *flatWorkspace {
	d, f := cfg.Dim, 4*cfg.Dim
	ws := &flatWorkspace{
		t: maxT, d: d, f: f, heads: cfg.Heads,
		x:      make([]float64, maxT*d),
		xhatF:  make([]float64, maxT*d),
		invF:   make([]float64, maxT),
		lnF:    make([]float64, maxT*d),
		dxh:    make([]float64, d),
		dx:     make([]float64, maxT*d),
		dact:   make([]float64, maxT*f),
		dln2:   make([]float64, maxT*d),
		dln1:   make([]float64, maxT*d),
		dln1b:  make([]float64, maxT*d),
		dlnout: make([]float64, maxT*d),
		dq:     make([]float64, maxT*d),
		dk:     make([]float64, maxT*d),
		dv:     make([]float64, maxT*d),
		dp:     make([]float64, maxT),
		dlg:    make([]float64, cfg.VocabSize),
		lg:     make([]float64, cfg.VocabSize),
	}
	tri := maxT * (maxT + 1) / 2
	for l := 0; l < cfg.Layers; l++ {
		ws.xhat1 = append(ws.xhat1, make([]float64, maxT*d))
		ws.inv1 = append(ws.inv1, make([]float64, maxT))
		ws.ln1 = append(ws.ln1, make([]float64, maxT*d))
		ws.q = append(ws.q, make([]float64, maxT*d))
		ws.k = append(ws.k, make([]float64, maxT*d))
		ws.v = append(ws.v, make([]float64, maxT*d))
		ws.attn = append(ws.attn, make([]float64, maxT*d))
		ws.probs = append(ws.probs, make([]float64, cfg.Heads*tri))
		ws.xhat2 = append(ws.xhat2, make([]float64, maxT*d))
		ws.inv2 = append(ws.inv2, make([]float64, maxT))
		ws.ln2 = append(ws.ln2, make([]float64, maxT*d))
		ws.h = append(ws.h, make([]float64, maxT*f))
		ws.act = append(ws.act, make([]float64, maxT*f))
	}
	return ws
}

func linearFwd(x, w, y []float64, t, in, out int) {
	for p := 0; p < t; p++ {
		yr := y[p*out : (p+1)*out]
		for j := range yr {
			yr[j] = 0
		}
		xr := x[p*in : (p+1)*in]
		for i := 0; i < in; i++ {
			xi := xr[i]
			if xi == 0 {
				continue
			}
			wr := w[i*out : (i+1)*out]
			for j := 0; j < out; j++ {
				yr[j] += xi * wr[j]
			}
		}
	}
}

// linearBwd 一次处理两个 token。dW 的累加是对整个权重矩阵的读改写，逐 token 处理时
// 每个 token 都要把 dw 刷一遍；两个 token 合并后刷新的次数减半，实测全连接层快 1.5–2 倍。
// 求和顺序因此与逐 token 版本略有不同，属最后几位的浮点差异。
func linearBwd(x, dy, w []float64, dx, dw []float64, t, in, out int) {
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
				wv := wr[j]
				acc0 += g0 * wv
				acc1 += g1 * wv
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

func lnFwd(x, gamma, beta, out, xhat, inv []float64, t, d int) {
	n := float64(d)
	for p := 0; p < t; p++ {
		xr := x[p*d : (p+1)*d]
		mean := 0.0
		for _, v := range xr {
			mean += v
		}
		mean /= n
		variance := 0.0
		for _, v := range xr {
			delta := v - mean
			variance += delta * delta
		}
		variance /= n
		is := 1 / math.Sqrt(variance+1e-5)
		inv[p] = is
		or := out[p*d : (p+1)*d]
		hr := xhat[p*d : (p+1)*d]
		for i := 0; i < d; i++ {
			hat := (xr[i] - mean) * is
			hr[i] = hat
			or[i] = hat*gamma[i] + beta[i]
		}
	}
}

func lnBwd(dout, xhat, gamma []float64, inv []float64, dx, dgamma, dbeta []float64, t, d int) {
	n := float64(d)
	for p := 0; p < t; p++ {
		sum, sumX := 0.0, 0.0
		for i := 0; i < d; i++ {
			g := dout[p*d+i] * gamma[i]
			sum += g
			sumX += g * xhat[p*d+i]
		}
		for i := 0; i < d; i++ {
			g := dout[p*d+i]
			dgamma[i] += g * xhat[p*d+i]
			dbeta[i] += g
			dx[p*d+i] += inv[p] * (g*gamma[i] - sum/n - xhat[p*d+i]*sumX/n)
		}
	}
}

func activate(cfg model.Config, h, out []float64, n int) {
	for i := 0; i < n; i++ {
		x := h[i]
		if cfg.GELU {
			out[i] = x * autograd.GeluCDF(x)
		} else if x > 0 {
			out[i] = x
		} else {
			out[i] = 0
		}
	}
}

func actBackward(cfg model.Config, h, dact []float64, n int) {
	for i := 0; i < n; i++ {
		x := h[i]
		if cfg.GELU {
			cdf := autograd.GeluCDF(x)
			pdf := math.Exp(-0.5*x*x) / math.Sqrt(2*math.Pi)
			dact[i] *= cdf + x*pdf
		} else if x <= 0 {
			dact[i] = 0
		}
	}
}

func attentionFwd(cfg model.Config, q, k, v, out, probs []float64, t, width int) {
	d := cfg.Dim
	var slopes []float64
	if cfg.ALiBi {
		slopes = model.ALiBiSlopes(cfg.Heads)
	}
	for i := 0; i < t*d; i++ {
		out[i] = 0
	}
	tri := t * (t + 1) / 2
	scale := 1 / math.Sqrt(float64(width))
	for h := 0; h < cfg.Heads; h++ {
		start := h * width
		base := h * tri
		for i := 0; i < t; i++ {
			row := probs[base+i*(i+1)/2 : base+(i+1)*(i+2)/2]
			qi := q[i*d+start : i*d+start+width]
			maxScore := math.Inf(-1)
			for j := 0; j <= i; j++ {
				kj := k[j*d+start : j*d+start+width]
				score := 0.0
				for c := 0; c < width; c++ {
					score += qi[c] * kj[c]
				}
				score *= scale
				if slopes != nil {
					score -= slopes[h] * float64(i-j)
				}
				row[j] = score
				if score > maxScore {
					maxScore = score
				}
			}
			sum := 0.0
			for j := range row {
				row[j] = math.Exp(row[j] - maxScore)
				sum += row[j]
			}
			for j := range row {
				row[j] /= sum
			}
			for c := 0; c < width; c++ {
				acc := 0.0
				for j := 0; j <= i; j++ {
					acc += row[j] * v[j*d+start+c]
				}
				out[i*d+start+c] = acc
			}
		}
	}
}

func attentionBwd(cfg model.Config, dout, q, k, v, probs, dq, dk, dv, dp []float64, t, width int, scale float64) {
	d := cfg.Dim
	tri := t * (t + 1) / 2
	for h := 0; h < cfg.Heads; h++ {
		start := h * width
		base := h * tri
		for i := 0; i < t; i++ {
			row := probs[base+i*(i+1)/2 : base+(i+1)*(i+2)/2]
			weighted := 0.0
			for j := 0; j <= i; j++ {
				acc := 0.0
				for c := 0; c < width; c++ {
					g := dout[i*d+start+c]
					acc += g * v[j*d+start+c]
					dv[j*d+start+c] += row[j] * g
				}
				dp[j] = acc
				weighted += row[j] * acc
			}
			for j := 0; j <= i; j++ {
				ds := row[j] * (dp[j] - weighted) * scale
				if ds == 0 {
					continue
				}
				for c := 0; c < width; c++ {
					dq[i*d+start+c] += ds * k[j*d+start+c]
					dk[j*d+start+c] += ds * q[i*d+start+c]
				}
			}
		}
	}
}

// forwardBackward 处理一条序列，把梯度累加到 g，返回该样本的归一化损失。
func (ws *flatWorkspace) forwardBackward(cfg model.Config, p, g *flatParams, ids, targets []int, mask []bool, weights []float64, normalizer float64) (float64, error) {
	t := len(ids)
	if t == 0 || t > cfg.Context || t > ws.t {
		return 0, fmt.Errorf("sequence length %d outside workspace capacity %d", t, ws.t)
	}
	d, f, heads := cfg.Dim, 4*cfg.Dim, cfg.Heads
	width := d / heads
	scale := 1 / math.Sqrt(float64(width))
	top := t * d

	for pos := 0; pos < t; pos++ {
		id := ids[pos]
		if id < 0 || id >= cfg.VocabSize {
			return 0, fmt.Errorf("token %d outside vocabulary", id)
		}
		row := ws.x[pos*d : (pos+1)*d]
		copy(row, p.tok[id*d:(id+1)*d])
		if !cfg.ALiBi {
			pr := p.pos[pos*d : (pos+1)*d]
			for i := 0; i < d; i++ {
				row[i] += pr[i]
			}
		}
	}

	for li := 0; li < cfg.Layers; li++ {
		lp := &p.l[li]
		lnFwd(ws.x, lp.g1, lp.b1, ws.ln1[li], ws.xhat1[li], ws.inv1[li], t, d)
		linearFwd(ws.ln1[li], lp.q, ws.q[li], t, d, d)
		linearFwd(ws.ln1[li], lp.k, ws.k[li], t, d, d)
		linearFwd(ws.ln1[li], lp.v, ws.v[li], t, d, d)
		attentionFwd(cfg, ws.q[li], ws.k[li], ws.v[li], ws.attn[li], ws.probs[li], t, width)
		linearFwd(ws.attn[li], lp.out, ws.dlnout, t, d, d)
		for i := 0; i < top; i++ {
			ws.x[i] += ws.dlnout[i]
		}
		lnFwd(ws.x, lp.g2, lp.b2, ws.ln2[li], ws.xhat2[li], ws.inv2[li], t, d)
		linearFwd(ws.ln2[li], lp.fc, ws.h[li], t, d, f)
		activate(cfg, ws.h[li], ws.act[li], t*f)
		linearFwd(ws.act[li], lp.proj, ws.dlnout, t, f, d)
		for i := 0; i < top; i++ {
			ws.x[i] += ws.dlnout[i]
		}
	}

	lnFwd(ws.x, p.fg, p.fb, ws.lnF, ws.xhatF, ws.invF, t, d)

	zeroAll(ws.dx)
	weightSum := 0.0
	for pos := 0; pos < t; pos++ {
		if !mask[pos] {
			continue
		}
		weight := 1.0
		if weights != nil {
			weight = weights[pos]
		}
		if !autograd.Finite(weight) || weight <= 0 {
			return 0, fmt.Errorf("supervised weight must be finite and positive")
		}
		weightSum += weight
	}
	if weightSum == 0 {
		return 0, fmt.Errorf("no supervised answer tokens")
	}
	denom := normalizer
	if denom == 0 {
		denom = weightSum
	}
	lossSum := 0.0
	for pos := 0; pos < t; pos++ {
		if !mask[pos] {
			continue
		}
		id := targets[pos]
		if id < 0 || id >= cfg.VocabSize {
			return 0, fmt.Errorf("target %d outside vocabulary", id)
		}
		weight := 1.0
		if weights != nil {
			weight = weights[pos]
		}
		ce := ws.logitsBackward(cfg, p, g, pos, id, weight/denom)
		lossSum += weight * ce
	}
	loss := lossSum / denom
	if !autograd.Finite(loss) {
		return 0, fmt.Errorf("loss is not finite")
	}

	for li := cfg.Layers - 1; li >= 0; li-- {
		lp := &p.l[li]
		gl := &g.l[li]
		// linearBwd 累加写入，这些缓冲区每层都必须先清零；其中 dlnout 在
		// 前向被当作临时区用过，不过滤会直接污染注意力反向。
		zeroAll(ws.dact, ws.dln2, ws.dlnout)
		// 残差顺序：x1 = x0 + attnProj，x2 = x1 + ffn(x1)。进入本段时 ws.dx
		// 是 dL/dx2，先由 FFN 分支消费，再在 lnBwd 中累加出 dL/dx1，供注意
		// 力分支使用。两条分支不能共用同一份副本。
		linearBwd(ws.act[li], ws.dx, lp.proj, ws.dact, gl.proj, t, f, d)
		actBackward(cfg, ws.h[li], ws.dact, t*f)
		linearBwd(ws.ln2[li], ws.dact, lp.fc, ws.dln2, gl.fc, t, d, f)
		lnBwd(ws.dln2, ws.xhat2[li], lp.g2, ws.inv2[li], ws.dx, gl.g2, gl.b2, t, d)
		// 注意力分支：输入梯度已是 dL/dx1。
		linearBwd(ws.attn[li], ws.dx, lp.out, ws.dlnout, gl.out, t, d, d)
		zeroAll(ws.dq, ws.dk, ws.dv)
		attentionBwd(cfg, ws.dlnout, ws.q[li], ws.k[li], ws.v[li], ws.probs[li], ws.dq, ws.dk, ws.dv, ws.dp, t, width, scale)
		zeroAll(ws.dln1)
		linearBwd(ws.ln1[li], ws.dq, lp.q, ws.dln1, gl.q, t, d, d)
		linearBwd(ws.ln1[li], ws.dk, lp.k, ws.dln1, gl.k, t, d, d)
		linearBwd(ws.ln1[li], ws.dv, lp.v, ws.dln1, gl.v, t, d, d)
		zeroAll(ws.dln1b)
		lnBwd(ws.dln1, ws.xhat1[li], lp.g1, ws.inv1[li], ws.dln1b, gl.g1, gl.b1, t, d)
		for i := 0; i < top; i++ {
			ws.dx[i] += ws.dln1b[i]
		}
	}

	for pos := 0; pos < t; pos++ {
		id := ids[pos]
		for i := 0; i < d; i++ {
			g.tok[id*d+i] += ws.dx[pos*d+i]
			if !cfg.ALiBi {
				g.pos[pos*d+i] += ws.dx[pos*d+i]
			}
		}
	}
	return loss, nil
}

// logitsBackward 在位置 pos 计算 logits 与交叉熵，把 head 与末层 LN 的梯度
// 累加到 g 与 ws.dx。返回该位置未加权的交叉熵。
func (ws *flatWorkspace) logitsBackward(cfg model.Config, p, g *flatParams, pos, target int, gradScale float64) float64 {
	d, v := cfg.Dim, cfg.VocabSize
	lg := ws.lg
	for j := 0; j < v; j++ {
		lg[j] = 0
	}
	base := pos * d
	for i := 0; i < d; i++ {
		xi := ws.lnF[base+i]
		hr := p.head[i*v : (i+1)*v]
		for j := 0; j < v; j++ {
			lg[j] += xi * hr[j]
		}
	}
	maxValue := lg[0]
	for _, x := range lg[1:] {
		if x > maxValue {
			maxValue = x
		}
	}
	sum := 0.0
	for j := 0; j < v; j++ {
		e := math.Exp(lg[j] - maxValue)
		ws.dlg[j] = e
		sum += e
	}
	for j := 0; j < v; j++ {
		ws.dlg[j] /= sum
	}
	ws.dlg[target]--
	ce := math.Log(sum) + maxValue - lg[target]
	// 反向按 (weight/denom) 缩放，与 weightedMaskedLossNormalized 一致。
	for j := 0; j < v; j++ {
		ws.dlg[j] *= gradScale
	}

	// head 反向：dhead += lnF^T dlogits；dlnF = head^T dlogits。
	dxh := ws.dxh
	for i := 0; i < d; i++ {
		dxh[i] = 0
	}
	for i := 0; i < d; i++ {
		xi := ws.lnF[base+i]
		hr := p.head[i*v : (i+1)*v]
		gh := g.head[i*v : (i+1)*v]
		acc := 0.0
		for j := 0; j < v; j++ {
			dl := ws.dlg[j]
			if dl == 0 {
				continue
			}
			acc += dl * hr[j]
			gh[j] += xi * dl
		}
		dxh[i] = acc
	}

	// 末层 LN 反向（单位置）
	n := float64(d)
	sumG, sumX := 0.0, 0.0
	for i := 0; i < d; i++ {
		gg := dxh[i] * p.fg[i]
		sumG += gg
		sumX += gg * ws.xhatF[base+i]
	}
	for i := 0; i < d; i++ {
		g.fg[i] += dxh[i] * ws.xhatF[base+i]
		g.fb[i] += dxh[i]
		ws.dx[base+i] += ws.invF[pos] * (dxh[i]*p.fg[i] - sumG/n - ws.xhatF[base+i]*sumX/n)
	}
	return ce
}

// FastBatchTrainer 用扁平内核替换批量梯度计算。权重只在每步开始复制一次，
// 每个 worker 持有自己的梯度缓冲与工作区，最后求和并按 batch 平均写回。
type FastBatchTrainer struct {
	model  *model.GPT
	cfg    model.Config
	params *flatParams
	grads  []*flatParams
	works  []*flatWorkspace
}

func NewFastBatchTrainer(m *model.GPT, workers, maxSeq int) (*FastBatchTrainer, error) {
	cfg := m.Config
	if !cfg.Fused {
		return nil, fmt.Errorf("fast kernel requires a fused config")
	}
	if workers < 1 || maxSeq < 1 || maxSeq > cfg.Context {
		return nil, fmt.Errorf("invalid fast kernel worker or sequence length")
	}
	b := &FastBatchTrainer{model: m, cfg: cfg, params: newFlatParams(cfg)}
	for i := 0; i < workers; i++ {
		g := newFlatParams(cfg)
		zeroFlat(g)
		b.grads = append(b.grads, g)
		b.works = append(b.works, newFlatWorkspace(cfg, maxSeq))
	}
	return b, nil
}

func (b *FastBatchTrainer) Gradients(examples []Example) (float64, error) {
	if len(examples) < len(b.works) {
		return 0, fmt.Errorf("batch must be at least workers")
	}
	loadFlat(b.model, b.params)
	for _, g := range b.grads {
		zeroFlat(g)
	}
	errs := make([]error, len(b.works))
	losses := make([]float64, len(b.works))
	var wait sync.WaitGroup
	for i := range b.works {
		wait.Add(1)
		go func(index int) {
			defer wait.Done()
			ws := b.works[index]
			grad := b.grads[index]
			for j := index; j < len(examples); j += len(b.works) {
				e := examples[j]
				var weights []float64
				if e.Weights != nil {
					weights = e.Weights[1:]
				}
				loss, err := ws.forwardBackward(b.cfg, b.params, grad, e.IDs[:len(e.IDs)-1], e.IDs[1:], e.Mask[1:], weights, e.LossNormalizer)
				if err != nil {
					errs[index] = err
					return
				}
				losses[index] += loss
			}
		}(i)
	}
	wait.Wait()
	total := 0.0
	for i, err := range errs {
		if err != nil {
			return 0, err
		}
		total += losses[i]
	}
	sum := b.grads[0]
	for i := 1; i < len(b.grads); i++ {
		addFlatInto(sum, b.grads[i])
	}
	writeFlatGrad(b.model, sum, 1/float64(len(examples)))
	return total / float64(len(examples)), nil
}
