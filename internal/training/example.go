package training

// Example is one encoded training row plus its loss metadata.
type Example struct {
	IDs            []int
	Mask           []bool
	Weights        []float64
	LossNormalizer float64
	DecisionPos    int
	DecisionID     int
}
