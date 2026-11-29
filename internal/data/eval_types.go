package data

// EvalCase is one offline chat evaluation row.
type EvalCase struct {
	ID       string    `json:"id"`
	Category string    `json:"category"`
	Question string    `json:"question"`
	History  []Message `json:"history,omitempty"`
	Match    string    `json:"match"`
	Forbid   string    `json:"forbid,omitempty"`
	Seen     bool      `json:"seen"`
}

// EvalResult is the generated output for one EvalCase.
type EvalResult struct {
	Case         EvalCase `json:"case"`
	Answer       string   `json:"answer"`
	Passed       bool     `json:"passed"`
	UnknownChars string   `json:"unknown_chars,omitempty"`
	Error        string   `json:"error,omitempty"`
}

// EvalScore aggregates chat evaluation passes.
type EvalScore struct {
	Passed int `json:"passed"`
	Total  int `json:"total"`
}
