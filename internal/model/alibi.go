package model

import "math"

// Fixed slopes from the ALiBi author's reference implementation (also for
// non-power-of-two head counts). Distances are measured in causal token steps.
func ALiBiSlopes(heads int) []float64 {
	power := 1
	for power <= heads/2 {
		power *= 2
	}
	powers := func(n int) []float64 {
		start := math.Pow(2, -math.Pow(2, -(math.Log2(float64(n))-3)))
		result := make([]float64, n)
		for i := range result {
			result[i] = math.Pow(start, float64(i+1))
		}
		return result
	}
	result := powers(power)
	if power != heads {
		extra := powers(2 * power)
		for i := 0; len(result) < heads; i += 2 {
			result = append(result, extra[i])
		}
	}
	return result
}
