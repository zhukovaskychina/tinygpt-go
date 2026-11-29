package main

import (
	"errors"
	"flag"
	"fmt"
	"math/rand"
	"os"
	"strings"
	"time"
	"unicode/utf8"
)

func main() {
	if err := run(os.Args[1:]); err != nil && !errors.Is(err, flag.ErrHelp) {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}

func run(args []string) error {
	if len(args) == 0 || args[0] == "help" || args[0] == "-h" || args[0] == "--help" {
		fmt.Println("TinyGPT (pure Go, CPU)\n  go run . train -data data/tiny.txt -steps 400\n  go run . generate -model out/model.json -prompt 我 -tokens 40\n  go run . train-chat -data data/persona/train-v2.jsonl\n  go run . chat\n  go run . serve -addr 127.0.0.1:8080\n  go run . eval-chat\n  go run . eval-reasoning\n  go run . extend-vocab\n  go run . inspect-protocol -input data/protocol/mcp-tools-call.json\n  go run . generate-protocol -input data/protocol/mcp-tools-call.json -tokens 0\nUse <command> -h for flags.")
		return nil
	}
	switch args[0] {
	case "model-init":
		return modelInitCommand(args[1:])
	case "train":
		return trainCommand(args[1:])
	case "generate":
		return generateCommand(args[1:])
	case "train-chat":
		return trainChatCommand(args[1:])
	case "chat":
		return chatCommand(args[1:])
	case "serve":
		return serveCommand(args[1:])
	case "eval-chat":
		return evalChatCommand(args[1:])
	case "eval-reasoning":
		return evalReasoningCommand(args[1:])
	case "extend-vocab":
		return extendVocabCommand(args[1:])
	case "inspect-protocol":
		return inspectProtocolCommand(args[1:])
	case "generate-protocol":
		return generateProtocolCommand(args[1:])
	default:
		return fmt.Errorf("unknown command %q; use help for supported commands", args[0])
	}
}

func readCorpus(path string) ([]string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	if !utf8.Valid(data) {
		return nil, fmt.Errorf("corpus must be UTF-8 text")
	}
	text := strings.TrimPrefix(string(data), "\ufeff")
	var lines []string
	for _, line := range strings.Split(text, "\n") {
		if line = strings.TrimSpace(line); line != "" {
			lines = append(lines, line)
		}
	}
	if len(lines) == 0 {
		return nil, fmt.Errorf("corpus has no non-empty lines")
	}
	return lines, nil
}

func corpusLoss(m *GPT, examples [][]int) float64 {
	sum := 0.0
	for _, seq := range examples {
		if len(seq) > m.Config.Context+1 {
			seq = seq[:m.Config.Context+1]
		}
		tape := &Tape{}
		logits, _ := m.Forward(tape, seq[:len(seq)-1])
		sum += sequenceLoss(tape, logits, seq[1:]).Data
	}
	return sum / float64(len(examples))
}

func trainCommand(args []string) error {
	fs := flag.NewFlagSet("train", flag.ContinueOnError)
	data := fs.String("data", "data/tiny.txt", "UTF-8 corpus: one training example per line")
	out := fs.String("out", "out/model.json", "inference checkpoint path")
	steps := fs.Int("steps", 400, "optimizer updates")
	dim := fs.Int("dim", 16, "hidden dimension")
	heads := fs.Int("heads", 4, "attention heads (must divide dim)")
	layers := fs.Int("layers", 1, "Transformer blocks")
	fused := fs.Bool("fused", false, "use fused forward/backward kernels for larger contexts")
	context := fs.Int("context", 16, "maximum context tokens")
	lr := fs.Float64("lr", .01, "Adam learning rate")
	seed := fs.Int64("seed", 42, "random seed")
	logEvery := fs.Int("log-every", 50, "log every N updates")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *steps < 1 || *logEvery < 1 || !finite(*lr) || *lr <= 0 || *out == "" {
		return fmt.Errorf("steps and log-every must be positive; lr must be finite and positive; out must be non-empty; no positional arguments")
	}
	lines, err := readCorpus(*data)
	if err != nil {
		return err
	}
	tok := NewTokenizer(strings.Join(lines, ""))
	if *context > 256 && !*fused {
		return fmt.Errorf("contexts above 256 require -fused in this educational implementation")
	}
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: *context, Dim: *dim, Heads: *heads, Layers: *layers, Fused: *fused}, *seed)
	if err != nil {
		return err
	}
	examples := make([][]int, len(lines))
	for i, line := range lines {
		ids, _ := tok.Encode(line)
		examples[i] = append(append([]int{BOS}, ids...), EOS)
	}
	fmt.Printf("examples=%d vocab=%d parameters=%d dim=%d heads=%d layers=%d context=%d\n", len(lines), tok.Size(), len(m.Parameters), *dim, *heads, *layers, *context)
	fmt.Printf("initial_mean_loss=%.6f\n", corpusLoss(m, examples))
	initialSample, err := Generate(m, tok, "", 40, .7, *seed)
	if err != nil {
		return err
	}
	fmt.Printf("initial_sample=%s\n", initialSample)
	optimizer := NewAdam(m.Parameters, *lr)
	rng := rand.New(rand.NewSource(*seed))
	started, total := time.Now(), 0.0
	for step := 1; step <= *steps; step++ {
		seq := examples[rng.Intn(len(examples))]
		if len(seq) > *context+1 {
			start := rng.Intn(len(seq) - *context)
			seq = seq[start : start+*context+1]
		}
		loss, err := m.TrainStep(seq[:len(seq)-1], seq[1:], optimizer)
		if err != nil {
			return fmt.Errorf("step %d: %w", step, err)
		}
		total += loss
		if step%*logEvery == 0 || step == *steps {
			fmt.Printf("step=%d loss=%.6f elapsed=%s\n", step, loss, time.Since(started).Round(time.Millisecond))
		}
	}
	fmt.Printf("final_mean_loss=%.6f average_step_loss=%.6f\n", corpusLoss(m, examples), total/float64(*steps))
	if err := SaveCheckpoint(*out, m, tok); err != nil {
		return err
	}
	fmt.Printf("saved=%s\n", *out)
	sample, err := Generate(m, tok, "", 40, .7, *seed)
	if err != nil {
		return err
	}
	fmt.Printf("final_sample=%s\n", sample)
	return nil
}

func generateCommand(args []string) error {
	fs := flag.NewFlagSet("generate", flag.ContinueOnError)
	file := fs.String("model", "out/model.json", "checkpoint path")
	prompt := fs.String("prompt", "", "prefix (characters must be in training vocabulary)")
	tokens := fs.Int("tokens", 40, "maximum new characters; stop at EOS")
	temperature := fs.Float64("temperature", .7, "positive sampling temperature")
	seed := fs.Int64("seed", 42, "sampling seed")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 {
		return fmt.Errorf("generate accepts flags only")
	}
	m, tok, err := LoadCheckpoint(*file)
	if err != nil {
		return err
	}
	text, err := Generate(m, tok, *prompt, *tokens, *temperature, *seed)
	if err != nil {
		return err
	}
	fmt.Println(text)
	return nil
}
