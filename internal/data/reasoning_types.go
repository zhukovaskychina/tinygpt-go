package data

// ReasonCase is one reasoning evaluation row.
type ReasonCase struct {
	ID              string   `json:"id"`
	Task            string   `json:"task"`
	Difficulty      string   `json:"difficulty"`
	Question        string   `json:"question"`
	Answer          string   `json:"answer"`
	Group           string   `json:"group"`
	Template        int      `json:"template"`
	Source          string   `json:"source,omitempty"`
	SourceVersion   string   `json:"source_version,omitempty"`
	License         string   `json:"license,omitempty"`
	SceneGroup      string   `json:"scene_group,omitempty"`
	Facts           []string `json:"facts,omitempty"`
	Rules           []string `json:"rules,omitempty"`
	Support         []string `json:"support,omitempty"`
	ProofDepth      *int     `json:"proof_depth,omitempty"`
	DistractorCount *int     `json:"distractor_count,omitempty"`
	TemplateFamily  string   `json:"template_family,omitempty"`
	Split           string   `json:"split,omitempty"`
	ParentID        string   `json:"parent_id,omitempty"`
	Variant         string   `json:"variant,omitempty"`
	InputChanged    *bool    `json:"input_changed,omitempty"`
	FactScene       string   `json:"fact_scene,omitempty"`
}

// ReasonResult is the generated output for one ReasonCase.
type ReasonResult struct {
	Case          ReasonCase `json:"case"`
	Generated     string     `json:"generated"`
	Predicted     string     `json:"predicted"`
	Correct       bool       `json:"correct"`
	Error         string     `json:"error,omitempty"`
	UnknownChars  int        `json:"unknown_chars"`
	FallbackRunes int        `json:"fallback_runes,omitempty"`
	Millis        int64      `json:"milliseconds"`
	StopReason    string     `json:"stop_reason"`
	Tokens        int        `json:"generated_tokens"`
}

// ReasonScore aggregates strict answer correctness for one slice.
type ReasonScore struct {
	Correct int `json:"correct"`
	Total   int `json:"total"`
	Format  int `json:"format"`
	Unknown int `json:"unknown_chars"`
}
