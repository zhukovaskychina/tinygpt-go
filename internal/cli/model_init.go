package cli

import (
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"tinygpt/internal/model"
	"tinygpt/internal/training"
)

// The template supplies only architecture/tokenizer by default. Converting
// weights is explicit, and never carries optimizer state.
func modelInitCommand(args []string) error {
	fs := flag.NewFlagSet("model-init", flag.ContinueOnError)
	template := fs.String("template", "", "checkpoint defining architecture and exact tokenizer")
	out := fs.String("out", "", "new checkpoint path (exclusive creation)")
	seed := fs.Int64("seed", 42, "fresh initialization seed")
	copyWeights := fs.Bool("copy-weights", false, "copy template weights instead of fresh random initialization; never copies Adam")
	position := fs.String("position", "keep", "position mode: keep, learned, alibi")
	activation := fs.String("activation", "keep", "FFN activation: keep, relu, gelu")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *template == "" || *out == "" || (*position != "keep" && *position != "learned" && *position != "alibi") {
		return fmt.Errorf("template, new out, and valid position mode required")
	}
	if *activation != "keep" && *activation != "relu" && *activation != "gelu" {
		return fmt.Errorf("-activation must be keep, relu, or gelu")
	}
	source, tok, err := training.LoadCheckpoint(*template)
	if err != nil {
		return err
	}
	c := source.Config
	if *position != "keep" {
		c.ALiBi = *position == "alibi"
	}
	if *activation != "keep" {
		c.GELU = *activation == "gelu"
	}
	m, err := model.NewGPT(c, *seed)
	if err != nil {
		return err
	}
	if *copyWeights {
		for i, p := range source.Parameters {
			m.Parameters[i].Data = p.Data
		}
	}
	data, err := training.CheckpointBytes(m, tok)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(*out), 0755); err != nil {
		return err
	}
	f, err := os.OpenFile(*out, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
	if err != nil {
		return err
	}
	_, writeErr := f.Write(data)
	closeErr := f.Close()
	if writeErr != nil {
		cleanupErr := os.Remove(*out)
		if cleanupErr != nil {
			return fmt.Errorf("write failed: %v; cleaning incomplete new checkpoint failed: %w", writeErr, cleanupErr)
		}
		return writeErr
	}
	if closeErr != nil {
		cleanupErr := os.Remove(*out)
		if cleanupErr != nil {
			return fmt.Errorf("close failed: %v; cleaning incomplete new checkpoint failed: %w", closeErr, cleanupErr)
		}
		return closeErr
	}
	fmt.Printf("initialized %s: seed=%d copy_weights=%t alibi=%t stored_parameters=%d\n", *out, *seed, *copyWeights, c.ALiBi, len(m.Parameters))
	return nil
}
