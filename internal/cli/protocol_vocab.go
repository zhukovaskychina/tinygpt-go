package cli

import (
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"tinygpt/internal/autograd"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func extendProtocolModel(source *model.GPT, old *tokenizer.Tokenizer, seed int64) (*model.GPT, *tokenizer.Tokenizer, error) {
	if old.Size() != source.Config.VocabSize {
		return nil, nil, fmt.Errorf("source model/tokenizer mismatch")
	}
	tok, err := tokenizer.ProtocolTokenizer(old)
	if err != nil {
		return nil, nil, err
	}
	target, err := copyModelToVocabulary(source, tok, seed)
	if err != nil {
		return nil, nil, err
	}
	return target, tok, nil
}

// targetVocabTokenizer 保留源词表的原始顺序，把目标文件里多出来的字符追加到末尾。
// 追加而非重排是旧 token ID 不变的前提，也让 CopyParameterPrefix 的前缀语义成立。
func targetVocabTokenizer(old *tokenizer.Tokenizer, target string) (*tokenizer.Tokenizer, []rune, error) {
	chars := append([]rune{}, old.Chars...)
	seen := make(map[rune]bool, len(chars))
	for _, r := range chars {
		seen[r] = true
	}
	var added []rune
	for _, r := range target {
		if !seen[r] {
			chars = append(chars, r)
			seen[r] = true
			added = append(added, r)
		}
	}
	tok, err := tokenizer.FromVocabulary(string(chars))
	if err != nil {
		return nil, nil, err
	}
	tok.ByteFallback = old.ByteFallback
	return tok, added, nil
}

// copyModelToVocabulary 新建目标词表的模型，按前缀拷贝旧权重，并校验旧字符的
// logits 逐位不变。新字符对应的嵌入行与输出列由 seed 随机初始化。
func copyModelToVocabulary(source *model.GPT, tok *tokenizer.Tokenizer, seed int64) (*model.GPT, error) {
	if len(source.Parameters) == 0 {
		return nil, fmt.Errorf("source model has no parameters")
	}
	c := source.Config
	c.VocabSize = tok.Size()
	target, err := model.NewGPT(c, seed)
	if err != nil {
		return nil, err
	}
	model.CopyParameterPrefix(source, target)
	// 新字符的输出列随机初始化后会与旧答案竞争 argmax，实测会让已训练任务出现
	// 乱码输出与格式错误。输出层没有 bias，logit = Σ LN(x)·head，所以"整列设成常数 c"
	// 得到的 logit 是 c·ΣLN(x)；LayerNorm 输出和为零，任何常数都只会得到约 0，
	// 起不到压制作用。把整列置 0 才让新字符的 logit 恒为 0，不与旧答案争夺 argmax。
	const untrainedLogit = 0.0
	oldSize := source.Config.VocabSize
	for i := range target.Head {
		for j := oldSize; j < c.VocabSize; j++ {
			target.Head[i][j].Data = untrainedLogit
		}
	}
	return target, nil
}

// verifyLegacyLogits 用只含旧词表 ID 的输入比较两个模型：旧词表范围内的 logits
// 必须逐位相同。这是"扩词表没有改变旧语言模型行为"的硬指标。
func verifyLegacyLogits(source, target *model.GPT, old *tokenizer.Tokenizer) (int, error) {
	limit := old.Size()
	if limit > 8 {
		limit = 8
	}
	if limit < 2 {
		return 0, fmt.Errorf("source vocabulary too small to verify")
	}
	ids := make([]int, 0, limit)
	for i := 0; i < limit; i++ {
		ids = append(ids, i)
	}
	before, err := source.Forward(&autograd.Tape{}, ids)
	if err != nil {
		return 0, err
	}
	after, err := target.Forward(&autograd.Tape{}, ids)
	if err != nil {
		return 0, err
	}
	if len(before) != len(after) {
		return 0, fmt.Errorf("position count changed: %d -> %d", len(before), len(after))
	}
	checked := 0
	for pos := range before {
		if len(after[pos]) < len(before[pos]) {
			return 0, fmt.Errorf("target head narrower at position %d", pos)
		}
		for j := range before[pos] {
			if !autograd.Finite(before[pos][j].Data) || !autograd.Finite(after[pos][j].Data) {
				return 0, fmt.Errorf("non-finite logit at position %d column %d", pos, j)
			}
			if before[pos][j].Data != after[pos][j].Data {
				return 0, fmt.Errorf("legacy logits changed at position %d column %d: %v != %v",
					pos, j, before[pos][j].Data, after[pos][j].Data)
			}
			checked++
		}
	}
	return checked, nil
}

func extendVocabCommand(args []string) error {
	fs := flag.NewFlagSet("extend-vocab", flag.ContinueOnError)
	sourcePath := fs.String("model", "out/rabbit-chat-4k.json", "legacy source checkpoint; never overwritten")
	out := fs.String("out", "out/rabbit-ascii-4k.json", "new checkpoint with the extended vocabulary")
	seed := fs.Int64("seed", 42, "initialization seed for new rows/columns")
	targetVocab := fs.String("target-vocab", "", "optional target vocabulary file; its characters are appended after the source vocabulary so legacy IDs are preserved")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *out == "" || dataset.SameFilePath(*sourcePath, *out) {
		return fmt.Errorf("source and destination must be distinct files")
	}
	if *targetVocab != "" && dataset.SameFilePath(*targetVocab, *sourcePath) {
		return fmt.Errorf("target vocabulary must not be the source checkpoint")
	}
	manifest := strings.TrimSuffix(*out, filepath.Ext(*out)) + "-migration.json"
	for _, p := range []string{*sourcePath, *out} {
		if dataset.SameFilePath(p, manifest) {
			return fmt.Errorf("migration manifest must not overwrite source/destination")
		}
	}
	if *targetVocab != "" && dataset.SameFilePath(*targetVocab, manifest) {
		return fmt.Errorf("migration manifest must not overwrite the target vocabulary")
	}
	m, old, err := training.LoadCheckpoint(*sourcePath)
	if err != nil {
		return err
	}

	var next *model.GPT
	var tok *tokenizer.Tokenizer
	var added []rune
	targetSHA := ""
	if *targetVocab != "" {
		targetBytes, readErr := os.ReadFile(*targetVocab)
		if readErr != nil {
			return readErr
		}
		targetSHA = fmt.Sprintf("%x", sha256.Sum256(targetBytes))
		tok, added, err = targetVocabTokenizer(old, string(targetBytes))
		if err != nil {
			return err
		}
		if tok.Size() <= old.Size() {
			return fmt.Errorf("target vocabulary adds no characters: %d -> %d", old.Size(), tok.Size())
		}
		next, err = copyModelToVocabulary(m, tok, *seed)
	} else {
		next, tok, err = extendProtocolModel(m, old, *seed)
	}
	if err != nil {
		return err
	}
	checked, err := verifyLegacyLogits(m, next, old)
	if err != nil {
		return fmt.Errorf("legacy logits verification failed: %w", err)
	}
	if err = training.SaveCheckpoint(*out, next, tok); err != nil {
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
	var saved training.Checkpoint
	if err = json.Unmarshal(destBytes, &saved); err != nil {
		return err
	}
	report := map[string]any{
		"source":                       *sourcePath,
		"destination":                  *out,
		"source_sha256":                fmt.Sprintf("%x", sha256.Sum256(sourceBytes)),
		"destination_sha256":           fmt.Sprintf("%x", sha256.Sum256(destBytes)),
		"checkpoint_version":           saved.Version,
		"old_vocab":                    old.Size(),
		"new_vocab":                    tok.Size(),
		"added_characters":             len(added),
		"added_character_list":         string(added),
		"added_ascii_control_runes":    len(tok.Chars) - len(old.Chars),
		"byte_fallback":                tok.ByteFallback,
		"old_parameters":               len(m.Parameters),
		"new_parameters":               len(next.Parameters),
		"context":                      next.Config.Context,
		"legacy_ids_preserved":         true,
		"legacy_logits_verified":       checked > 0,
		"legacy_logits_checked_values": checked,
		"new_parameters_seed":          *seed,
		"training_performed":           false,
	}
	if *targetVocab != "" {
		report["target_vocab"] = *targetVocab
		report["target_vocab_sha256"] = targetSHA
	}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return err
	}
	if err = os.WriteFile(manifest, data, 0644); err != nil {
		return err
	}
	fmt.Printf("saved=%s vocab=%d->%d parameters=%d->%d context=%d legacy_logits_verified=%d new_tokens_untrained=true\nmanifest=%s\n",
		*out, old.Size(), tok.Size(), len(m.Parameters), len(next.Parameters), next.Config.Context, checked, manifest)
	return nil
}
