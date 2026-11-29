package training

import (
	"fmt"
	"sync"
	"tinygpt/internal/autograd"
	trainloss "tinygpt/internal/loss"
	"tinygpt/internal/model"
)

// Workers own gradients and graphs. Only the coordinator applies Adam after all
// workers finish; no parameter is read while another goroutine updates it.
type BatchTrainer struct {
	model   *model.GPT
	workers []*model.GPT
}

const CounterfactualRankingMargin = 1.0

func NewBatchTrainer(m *model.GPT, count int) (*BatchTrainer, error) {
	if count < 1 || count > 8 {
		return nil, fmt.Errorf("workers must be in [1,8]")
	}
	b := &BatchTrainer{model: m, workers: make([]*model.GPT, count)}
	for i := range b.workers {
		copy, err := model.NewGPT(m.Config, 0)
		if err != nil {
			return nil, err
		}
		b.workers[i] = copy
	}
	return b, nil
}
func ExampleBackward(m *model.GPT, e Example, clear bool) (float64, error) {
	var weights []float64
	if e.Weights != nil {
		weights = e.Weights[1:]
	}
	return m.BackwardWeightedNormalized(e.IDs[:len(e.IDs)-1], e.IDs[1:], e.Mask[1:], weights, e.LossNormalizer, clear)
}
func (b *BatchTrainer) Gradients(examples []Example) (float64, error) {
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
		go func(index int, local *model.GPT) {
			defer wait.Done()
			for i := index; i < len(examples); i += len(b.workers) {
				loss, err := ExampleBackward(local, examples[i], false)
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

func CounterfactualPairBackward(m *model.GPT, left, right Example, rankingWeight float64, clear bool) (float64, error) {
	if left.DecisionPos < 0 || right.DecisionPos < 0 || left.DecisionID == right.DecisionID || !autograd.Finite(rankingWeight) || rankingWeight <= 0 {
		return 0, fmt.Errorf("invalid counterfactual ranking pair")
	}
	if clear {
		m.ZeroGrad()
	}
	tape := &autograd.Tape{}
	leftLogits, err := m.ForwardMasked(tape, left.IDs[:len(left.IDs)-1], left.Mask[1:])
	if err != nil {
		return 0, err
	}
	rightLogits, err := m.ForwardMasked(tape, right.IDs[:len(right.IDs)-1], right.Mask[1:])
	if err != nil {
		return 0, err
	}
	if left.DecisionPos >= len(leftLogits) || right.DecisionPos >= len(rightLogits) {
		return 0, fmt.Errorf("counterfactual answer position is outside model input")
	}
	var leftWeights, rightWeights []float64
	if left.Weights != nil {
		leftWeights = left.Weights[1:]
	}
	if right.Weights != nil {
		rightWeights = right.Weights[1:]
	}
	leftLM, err := model.WeightedMaskedLoss(tape, leftLogits, left.IDs[1:], left.Mask[1:], leftWeights)
	if err != nil {
		return 0, err
	}
	rightLM, err := model.WeightedMaskedLoss(tape, rightLogits, right.IDs[1:], right.Mask[1:], rightWeights)
	if err != nil {
		return 0, err
	}
	ranking, err := trainloss.CounterfactualRankingLoss(tape, leftLogits[left.DecisionPos], rightLogits[right.DecisionPos], left.DecisionID, right.DecisionID, CounterfactualRankingMargin)
	if err != nil {
		return 0, err
	}
	// Divide by the two examples later in the batch aggregator. Multiplying
	// the pair term by two keeps rankingWeight's scale independent of batch size.
	loss := tape.Add(tape.Add(leftLM, rightLM), tape.Scale(ranking, 2*rankingWeight))
	if !autograd.Finite(loss.Data) {
		return 0, fmt.Errorf("counterfactual pair loss is not finite")
	}
	tape.Backward(loss)
	return loss.Data, nil
}

func (b *BatchTrainer) CounterfactualPairGradients(examples []Example, rankingWeight float64) (float64, error) {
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
		go func(index int, local *model.GPT) {
			defer wait.Done()
			for pair := index; pair < len(examples)/2; pair += len(b.workers) {
				loss, err := CounterfactualPairBackward(local, examples[2*pair], examples[2*pair+1], rankingWeight, false)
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

func RenameConsistencyPairBackward(m *model.GPT, left, right Example, consistencyWeight float64, clear bool) (float64, error) {
	if left.DecisionPos < 0 || right.DecisionPos < 0 || left.DecisionID != right.DecisionID || !autograd.Finite(consistencyWeight) || consistencyWeight < 0 {
		return 0, fmt.Errorf("invalid same-label rename consistency pair")
	}
	if clear {
		m.ZeroGrad()
	}
	tape := &autograd.Tape{Fused: m.Config.Fused}
	leftLogits, err := m.ForwardMasked(tape, left.IDs[:len(left.IDs)-1], left.Mask[1:])
	if err != nil {
		return 0, err
	}
	rightLogits, err := m.ForwardMasked(tape, right.IDs[:len(right.IDs)-1], right.Mask[1:])
	if err != nil {
		return 0, err
	}
	if left.DecisionPos >= len(leftLogits) || right.DecisionPos >= len(rightLogits) {
		return 0, fmt.Errorf("rename-consistency answer position is outside model input")
	}
	var leftWeights, rightWeights []float64
	if left.Weights != nil {
		leftWeights = left.Weights[1:]
	}
	if right.Weights != nil {
		rightWeights = right.Weights[1:]
	}
	leftLM, err := model.WeightedMaskedLoss(tape, leftLogits, left.IDs[1:], left.Mask[1:], leftWeights)
	if err != nil {
		return 0, err
	}
	rightLM, err := model.WeightedMaskedLoss(tape, rightLogits, right.IDs[1:], right.Mask[1:], rightWeights)
	if err != nil {
		return 0, err
	}
	loss := tape.Add(leftLM, rightLM)
	if consistencyWeight > 0 {
		consistency, consistencyErr := trainloss.SymmetricRenameConsistencyKL(tape, leftLogits[left.DecisionPos], rightLogits[right.DecisionPos])
		if consistencyErr != nil {
			return 0, consistencyErr
		}
		// The batch aggregator divides by examples, so 2*lambda makes the
		// resulting objective mean(CE per example) + lambda*mean(KL per pair).
		loss = tape.Add(loss, tape.Scale(consistency, 2*consistencyWeight))
	}
	if !autograd.Finite(loss.Data) {
		return 0, fmt.Errorf("rename-consistency pair loss is not finite")
	}
	tape.Backward(loss)
	return loss.Data, nil
}

func (b *BatchTrainer) RenameConsistencyPairGradients(examples []Example, consistencyWeight float64) (float64, error) {
	if len(examples) == 0 || len(examples)%2 != 0 || len(examples)/2 < len(b.workers) {
		return 0, fmt.Errorf("rename consistency requires at least one pair per worker")
	}
	if !autograd.Finite(consistencyWeight) || consistencyWeight < 0 {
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
		go func(index int, local *model.GPT) {
			defer wait.Done()
			for pair := index; pair < len(examples)/2; pair += len(b.workers) {
				loss, err := RenameConsistencyPairBackward(local, examples[2*pair], examples[2*pair+1], consistencyWeight, false)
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
