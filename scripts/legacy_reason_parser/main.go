// Command legacy_reason_parser applies the project's strict offline parsers to GPU-generated text.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"strings"

	"tinygpt/internal/data"
	"tinygpt/internal/generate"
)

func main() {
	in := json.NewDecoder(os.Stdin)
	out := json.NewEncoder(os.Stdout)
	for {
		var r struct {
			Text string
			Stop bool
		}
		err := in.Decode(&r)
		if err == io.EOF {
			return
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		var direct, proof string
		if r.Stop {
			direct, _ = data.ParseDirectReasonAnswer(r.Text)
			// Proof mode's original ReplyStatus trims before ParseDecodedReason.
			proof, _ = data.ParseDecodedReason(strings.TrimSpace(r.Text), generate.DecodeStatus{Reason: "stop"})
		}
		if err := out.Encode(map[string]string{"direct": direct, "proof": proof}); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	}
}
