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

const counterfactualRankingMargin = 1.0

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
	return m.backwardWeightedNormalized(e.ids[:len(e.ids)-1], e.ids[1:], e.mask[1:], weights, e.lossNormalizer, clear)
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

func counterfactualPairBackward(m *GPT, left, right supervisedExample, rankingWeight float64, clear bool) (float64, error) {
	if left.decisionPos < 0 || right.decisionPos < 0 || left.decisionID == right.decisionID || !finite(rankingWeight) || rankingWeight <= 0 {
		return 0, fmt.Errorf("invalid counterfactual ranking pair")
	}
	if clear {
		m.ZeroGrad()
	}
	tape := &Tape{}
	leftLogits, err := m.ForwardMasked(tape, left.ids[:len(left.ids)-1], left.mask[1:])
	if err != nil {
		return 0, err
	}
	rightLogits, err := m.ForwardMasked(tape, right.ids[:len(right.ids)-1], right.mask[1:])
	if err != nil {
		return 0, err
	}
	if left.decisionPos >= len(leftLogits) || right.decisionPos >= len(rightLogits) {
		return 0, fmt.Errorf("counterfactual answer position is outside model input")
	}
	var leftWeights, rightWeights []float64
	if left.weights != nil {
		leftWeights = left.weights[1:]
	}
	if right.weights != nil {
		rightWeights = right.weights[1:]
	}
	leftLM, err := weightedMaskedLoss(tape, leftLogits, left.ids[1:], left.mask[1:], leftWeights)
	if err != nil {
		return 0, err
	}
	rightLM, err := weightedMaskedLoss(tape, rightLogits, right.ids[1:], right.mask[1:], rightWeights)
	if err != nil {
		return 0, err
	}
	ranking, err := counterfactualRankingLoss(tape, leftLogits[left.decisionPos], rightLogits[right.decisionPos], left.decisionID, right.decisionID, counterfactualRankingMargin)
	if err != nil {
		return 0, err
	}
	// Divide by the two examples later in the batch aggregator. Multiplying
	// the pair term by two keeps rankingWeight's scale independent of batch size.
	loss := tape.Add(tape.Add(leftLM, rightLM), tape.Scale(ranking, 2*rankingWeight))
	if !finite(loss.Data) {
		return 0, fmt.Errorf("counterfactual pair loss is not finite")
	}
	tape.Backward(loss)
	return loss.Data, nil
}

func (b *batchTrainer) counterfactualPairGradients(examples []supervisedExample, rankingWeight float64) (float64, error) {
	if len(examples) == 0 || len(examples)%2 != 0 || len(examples)/2 < len(b.workers) {
		return 0, fmt.Errorf("counterfactual ranking needs at least one pair per worker")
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
			for pair := index; pair < len(examples)/2; pair += len(b.workers) {
				loss, err := counterfactualPairBackward(local, examples[2*pair], examples[2*pair+1], rankingWeight, false)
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

func renameConsistencyPairBackward(m *GPT, left, right supervisedExample, consistencyWeight float64, clear bool) (float64, error) {
	if left.decisionPos < 0 || right.decisionPos < 0 || left.decisionID != right.decisionID || !finite(consistencyWeight) || consistencyWeight < 0 {
		return 0, fmt.Errorf("invalid same-label rename consistency pair")
	}
	if clear {
		m.ZeroGrad()
	}
	tape := &Tape{Fused: m.Config.Fused}
	leftLogits, err := m.ForwardMasked(tape, left.ids[:len(left.ids)-1], left.mask[1:])
	if err != nil {
		return 0, err
	}
	rightLogits, err := m.ForwardMasked(tape, right.ids[:len(right.ids)-1], right.mask[1:])
	if err != nil {
		return 0, err
	}
	if left.decisionPos >= len(leftLogits) || right.decisionPos >= len(rightLogits) {
		return 0, fmt.Errorf("rename-consistency answer position is outside model input")
	}
	var leftWeights, rightWeights []float64
	if left.weights != nil {
		leftWeights = left.weights[1:]
	}
	if right.weights != nil {
		rightWeights = right.weights[1:]
	}
	leftLM, err := weightedMaskedLoss(tape, leftLogits, left.ids[1:], left.mask[1:], leftWeights)
	if err != nil {
		return 0, err
	}
	rightLM, err := weightedMaskedLoss(tape, rightLogits, right.ids[1:], right.mask[1:], rightWeights)
	if err != nil {
		return 0, err
	}
	loss := tape.Add(leftLM, rightLM)
	if consistencyWeight > 0 {
		consistency, consistencyErr := symmetricRenameConsistencyKL(tape, leftLogits[left.decisionPos], rightLogits[right.decisionPos])
		if consistencyErr != nil {
			return 0, consistencyErr
		}
		// The batch aggregator divides by examples, so 2*lambda makes the
		// resulting objective mean(CE per example) + lambda*mean(KL per pair).
		loss = tape.Add(loss, tape.Scale(consistency, 2*consistencyWeight))
	}
	if !finite(loss.Data) {
		return 0, fmt.Errorf("rename-consistency pair loss is not finite")
	}
	tape.Backward(loss)
	return loss.Data, nil
}

func (b *batchTrainer) renameConsistencyPairGradients(examples []supervisedExample, consistencyWeight float64) (float64, error) {
	if len(examples) == 0 || len(examples)%2 != 0 || len(examples)/2 < len(b.workers) {
		return 0, fmt.Errorf("rename consistency requires at least one pair per worker")
	}
	if !finite(consistencyWeight) || consistencyWeight < 0 {
		return 0, fmt.Errorf("rename-consistency weight must be finite and non-negative")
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
			for pair := index; pair < len(examples)/2; pair += len(b.workers) {
				loss, err := renameConsistencyPairBackward(local, examples[2*pair], examples[2*pair+1], consistencyWeight, false)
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
	for j, parameter := range b.model.Parameters {
		sum := 0.0
		for _, worker := range b.workers {
			sum += worker.Parameters[j].Grad
		}
		parameter.Grad = sum / float64(len(examples))
	}
	return total / float64(len(examples)), nil
}
