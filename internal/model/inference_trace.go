package model

// TokenTrace is a read-only snapshot of one position in the normal KV decoder.
// Attention contains [heads, position+1] probabilities, not a full T×T matrix.
type TokenTrace struct {
	Position  int          `json:"position"`
	Embedding []float64    `json:"embedding"`
	Blocks    []BlockTrace `json:"blocks"`
	FinalNorm []float64    `json:"final_norm"`
}

type BlockTrace struct {
	Input              []float64   `json:"input"`
	Normalized         []float64   `json:"normalized"`
	Q                  []float64   `json:"q"`
	K                  []float64   `json:"k"`
	V                  []float64   `json:"v"`
	Attention          [][]float64 `json:"attention"`
	Combined           []float64   `json:"combined"`
	AttentionProjected []float64   `json:"attention_projected"`
	AfterAttention     []float64   `json:"after_attention"`
	FFNNorm            []float64   `json:"ffn_norm"`
	FFNPreActivation   []float64   `json:"ffn_pre_activation"`
	FFNActivated       []float64   `json:"ffn_activated"`
	FFNProjected       []float64   `json:"ffn_projected"`
	Output             []float64   `json:"output"`
}

func (s *Decoder) TraceNext(id int) ([]float64, *TokenTrace, error) {
	trace := &TokenTrace{}
	logits, err := s.next(id, trace)
	if err != nil {
		return nil, nil, err
	}
	return logits, trace, nil
}
