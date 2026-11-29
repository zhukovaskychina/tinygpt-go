package main

import (
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

func extendProtocolModel(source *GPT, old *Tokenizer, seed int64) (*GPT, *Tokenizer, error) {
	if old.Size() != source.Config.VocabSize {
		return nil, nil, fmt.Errorf("source model/tokenizer mismatch")
	}
	tok, err := protocolTokenizer(old)
	if err != nil {
		return nil, nil, err
	}
	c := source.Config
	c.VocabSize = tok.Size()
	target, err := NewGPT(c, seed)
	if err != nil {
		return nil, nil, err
	}
	copyParameterPrefix(source, target)
	return target, tok, nil
}

func sameFilePath(a, b string) bool {
	x, errA := filepath.Abs(a)
	y, errB := filepath.Abs(b)
	if errA == nil && errB == nil && (filepath.Clean(x) == filepath.Clean(y) || runtime.GOOS == "windows" && strings.EqualFold(filepath.Clean(x), filepath.Clean(y))) {
		return true
	}
	i, errA := os.Stat(a)
	j, errB := os.Stat(b)
	return errA == nil && errB == nil && os.SameFile(i, j)
}

func extendVocabCommand(args []string) error {
	fs := flag.NewFlagSet("extend-vocab", flag.ContinueOnError)
	sourcePath := fs.String("model", "out/rabbit-chat-4k.json", "legacy source checkpoint; never overwritten")
	out := fs.String("out", "out/rabbit-ascii-4k.json", "new checkpoint with ASCII and UTF-8 byte fallback (v4 for GELU, v3 for ReLU with ALiBi, otherwise v2)")
	seed := fs.Int64("seed", 42, "initialization seed for new rows/columns")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *out == "" || sameFilePath(*sourcePath, *out) {
		return fmt.Errorf("source and destination must be distinct files")
	}
	manifest := strings.TrimSuffix(*out, filepath.Ext(*out)) + "-migration.json"
	if sameFilePath(*sourcePath, manifest) || sameFilePath(*out, manifest) {
		return fmt.Errorf("migration manifest must not overwrite source/destination")
	}
	m, old, err := LoadCheckpoint(*sourcePath)
	if err != nil {
		return err
	}
	next, tok, err := extendProtocolModel(m, old, *seed)
	if err != nil {
		return err
	}
	if err = SaveCheckpoint(*out, next, tok); err != nil {
		return err
	}
	sourceBytes, err := os.ReadFile(*sourcePath)
	if err != nil {
		return err
	}
	destBytes, err := os.ReadFile(*out)
	if err != nil {
		return err
	}
	var saved checkpoint
	if err = json.Unmarshal(destBytes, &saved); err != nil {
		return err
	}
	report := map[string]any{"source": *sourcePath, "destination": *out, "source_sha256": fmt.Sprintf("%x", sha256.Sum256(sourceBytes)), "destination_sha256": fmt.Sprintf("%x", sha256.Sum256(destBytes)), "checkpoint_version": saved.Version, "old_vocab": old.Size(), "new_vocab": tok.Size(), "added_ascii_control_runes": len(tok.Chars) - len(old.Chars), "byte_fallback_tokens": 256, "old_parameters": len(m.Parameters), "new_parameters": len(next.Parameters), "context": next.Config.Context, "legacy_ids_preserved": true, "new_parameters_seed": *seed, "training_performed": false}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	if err = os.WriteFile(manifest, data, 0644); err != nil {
		return err
	}
	fmt.Printf("saved=%s vocab=%d->%d parameters=%d->%d context=%d new_tokens_untrained=true\nmanifest=%s\n", *out, old.Size(), tok.Size(), len(m.Parameters), len(next.Parameters), next.Config.Context, manifest)
	return nil
}
