package autograd

import "math"

// 融合路径的数学与标量路径相同，但不为每次乘加单独创建 Value。
// 每个输出仍有 Grad；在 Tape 中插入一次自定义反传，按矩阵公式累加到输入。
func FusedLinear(t *Tape, x []*Value, w Matrix) []*Value {
	out := make([]*Value, len(w[0]))
	for j := range out {
		sum := 0.0
		for i := range x {
			sum += x[i].Data * w[i][j].Data
		}
		out[j] = t.node(sum, nil, nil, 0, 0)
	}
	t.Nodes = append(t.Nodes, &Value{backward: func() {
		for j, y := range out {
			if y.Grad == 0 {
				continue
			}
			for i, a := range x {
				// y=xW: dx += dy W^T; dW += x^T dy。
				a.Grad += y.Grad * w[i][j].Data
				w[i][j].Grad += y.Grad * a.Data
			}
		}
	}})
	return out
}

func FusedLayerNorm(t *Tape, x, gamma, beta []*Value) []*Value {
	n := float64(len(x))
	mean := 0.0
	for _, v := range x {
		mean += v.Data
	}
	mean /= n
	variance := 0.0
	for _, v := range x {
		d := v.Data - mean
		variance += d * d
	}
	variance /= n
	invStd := 1 / math.Sqrt(variance+1e-5)
	xhat := make([]float64, len(x))
	out := make([]*Value, len(x))
	for i := range x {
		xhat[i] = (x[i].Data - mean) * invStd
		out[i] = t.node(xhat[i]*gamma[i].Data+beta[i].Data, nil, nil, 0, 0)
	}
	t.Nodes = append(t.Nodes, &Value{backward: func() {
		sum, sumX := 0.0, 0.0
		for i, y := range out {
			g := y.Grad * gamma[i].Data
			sum += g
			sumX += g * xhat[i]
		}
		for i, y := range out {
			gamma[i].Grad += y.Grad * xhat[i]
			beta[i].Grad += y.Grad
			x[i].Grad += invStd * (y.Grad*gamma[i].Data - sum/n - xhat[i]*sumX/n)
		}
	}})
	return out
}

func FusedCrossEntropy(t *Tape, logits []*Value, target int) *Value {
	maxValue := logits[0].Data
	for _, v := range logits {
		maxValue = math.Max(maxValue, v.Data)
	}
	prob := make([]float64, len(logits))
	sum := 0.0
	for i, v := range logits {
		prob[i] = math.Exp(v.Data - maxValue)
		sum += prob[i]
	}
	for i := range prob {
		prob[i] /= sum
	}
	out := t.node(math.Log(sum)+maxValue-logits[target].Data, nil, nil, 0, 0)
	out.backward = func() {
		for i, v := range logits {
			g := prob[i]
			if i == target {
				g--
			}
			v.Grad += out.Grad * g
		}
	}
	return out
}

// fusedCausalAttention 使用完整的因果注意力，不缩短窗口、不抽样历史。
// 每个头仅存下三角概率，总量 H*T*(T+1)/2 个 float64。
func FusedCausalAttention(t *Tape, q, k, v Matrix, heads int, bias ...[]float64) Matrix {
	var slopes []float64
	if len(bias) > 0 {
		slopes = bias[0]
	}
	n, d := len(q), len(q[0])
	width := d / heads
	scale := 1 / math.Sqrt(float64(width))
	qData, kData, vData := make([]float64, n*d), make([]float64, n*d), make([]float64, n*d)
	out := make(Matrix, n)
	for i := 0; i < n; i++ {
		out[i] = make([]*Value, d)
		for c := 0; c < d; c++ {
			qData[i*d+c] = q[i][c].Data
			kData[i*d+c] = k[i][c].Data
			vData[i*d+c] = v[i][c].Data
			out[i][c] = t.node(0, nil, nil, 0, 0)
		}
	}
	probs := make([][]float64, heads)
	for h := 0; h < heads; h++ {
		probs[h] = make([]float64, n*(n+1)/2)
		start := h * width
		for i := 0; i < n; i++ {
			row := probs[h][i*(i+1)/2 : (i+1)*(i+2)/2]
			maxScore := math.Inf(-1)
			for j := 0; j <= i; j++ {
				score := 0.0
				for c := start; c < start+width; c++ {
					score += qData[i*d+c] * kData[j*d+c]
				}
				row[j] = score * scale
				if slopes != nil {
					row[j] -= slopes[h] * float64(i-j)
				}
				maxScore = math.Max(maxScore, row[j])
			}
			sum := 0.0
			for j := range row {
				row[j] = math.Exp(row[j] - maxScore)
				sum += row[j]
			}
			for j := range row {
				row[j] /= sum
				for c := start; c < start+width; c++ {
					out[i][c].Data += row[j] * vData[j*d+c]
				}
			}
		}
	}
	t.Nodes = append(t.Nodes, &Value{backward: func() {
		dp := make([]float64, n)
		for h := 0; h < heads; h++ {
			start := h * width
			for i := 0; i < n; i++ {
				row := probs[h][i*(i+1)/2 : (i+1)*(i+2)/2]
				weighted := 0.0
				for j, p := range row {
					dp[j] = 0
					for c := start; c < start+width; c++ {
						// O=P V -> dP=dO V^T; dV=P^T dO。
						g := out[i][c].Grad
						dp[j] += g * vData[j*d+c]
						v[j][c].Grad += p * g
					}
					weighted += p * dp[j]
				}
				for j, p := range row {
					// Softmax: dS_j=P_j*(dP_j-sum(P*dP))。
					ds := p * (dp[j] - weighted) * scale
					for c := start; c < start+width; c++ {
						q[i][c].Grad += ds * kData[j*d+c]
						k[j][c].Grad += ds * qData[i*d+c]
					}
				}
			}
		}
	}})
	return out
}
