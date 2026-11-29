// Package optim holds the parameter update rule.
package optim

import (
	"fmt"
	"math"

	"tinygpt/internal/autograd"
)

// Adam 保存一阶、二阶梯度动量；Params 里的 Value 就是真正被修改的权重。
type Adam struct {
	params []*autograd.Value
	m, v   []float64
	step   int
	lr     float64
}

func NewAdam(params []*autograd.Value, lr float64) *Adam {
	return &Adam{params: params, m: make([]float64, len(params)), v: make([]float64, len(params)), lr: lr}
}

func (a *Adam) ParamCount() int { return len(a.params) }

// RestoreMoments adopts a checkpointed optimizer state.
func (a *Adam) RestoreMoments(m, v []float64, step int, lr float64) {
	a.m, a.v, a.step, a.lr = m, v, step, lr
}

func (a *Adam) Step() error {
	if !autograd.Finite(a.lr) || a.lr <= 0 {
		return fmt.Errorf("learning rate must be finite and positive")
	}
	norm := 0.0
	for _, p := range a.params {
		if !autograd.Finite(p.Grad) {
			return fmt.Errorf("non-finite gradient")
		}
		if p.Grad != 0 {
			norm = math.Hypot(norm, p.Grad)
		}
	}
	clip := 1.0
	if norm > 1 {
		clip = 1 / norm
	}
	a.step++
	bias1, bias2 := 1-math.Pow(.9, float64(a.step)), 1-math.Pow(.999, float64(a.step))
	for i, p := range a.params {
		g := p.Grad * clip
		if g == 0 && a.m[i] == 0 && a.v[i] == 0 {
			continue
		}
		a.m[i] = .9*a.m[i] + .1*g
		a.v[i] = .999*a.v[i] + .001*g*g
		mhat := a.m[i] / bias1
		vhat := a.v[i] / bias2
		p.Data -= a.lr * mhat / (math.Sqrt(vhat) + 1e-8)
	}
	return nil
}

// Snapshot returns the current moments for checkpointing.
func (a *Adam) Snapshot() (m, v []float64, step int) { return a.m, a.v, a.step }

// StepCount returns the number of applied updates.
func (a *Adam) StepCount() int { return a.step }
