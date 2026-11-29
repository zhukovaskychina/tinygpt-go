package main

import (
	"fmt"
	"sync"
)

// Workers own gradients and graphs. Only the coordinator applies Adam after all
// workers finish; no parameter is read while another goroutine updates it.
type batchTrainer struct {
	model   *GPT
	workers []*GPT
}

func newBatchTrainer(m *GPT, count int) (*batchTrainer, error) {
	if count < 1 || count > 8 {
		return nil, fmt.Errorf("workers must be in [1,8]")
	}
	b := &batchTrainer{model: m, workers: make([]*GPT, count)}
	for i := range b.workers {
		copy, err := NewGPT(m.Config, 0)
		if err != nil {
			return nil, err
		}
		b.workers[i] = copy
	}
	return b, nil
}
func exampleBackward(m *GPT, e supervisedExample, clear bool) (float64, error) {
	var weights []float64
	if e.weights != nil {
		weights = e.weights[1:]
	}
	return m.backwardWeighted(e.ids[:len(e.ids)-1], e.ids[1:], e.mask[1:], weights, clear)
}
func (b *batchTrainer) gradients(examples []supervisedExample) (float64, error) {
	if len(examples) < len(b.workers) {
		return 0, fmt.Errorf("batch must be at least workers")
	}
	losses := make([]float64, len(b.workers))
	errors := make([]error, len(b.workers))
	var wait sync.WaitGroup
	for worker, m := range b.workers {
		for j, p := range m.Parameters {
			p.Data = b.model.Parameters[j].Data
		}
		m.ZeroGrad()
		wait.Add(1)
		go func(index int, local *GPT) {
			defer wait.Done()
			for i := index; i < len(examples); i += len(b.workers) {
				loss, err := exampleBackward(local, examples[i], false)
				if err != nil {
					errors[index] = err
					return
				}
				losses[index] += loss
			}
		}(worker, m)
	}
	wait.Wait()
	total := 0.0
	for i, err := range errors {
		if err != nil {
			return 0, err
		}
		total += losses[i]
	}
	for j, p := range b.model.Parameters {
		sum := 0.0
		for _, m := range b.workers {
			sum += m.Parameters[j].Grad
		}
		p.Grad = sum / float64(len(examples))
	}
	return total / float64(len(examples)), nil
}
