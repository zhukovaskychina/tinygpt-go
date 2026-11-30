package cli

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
	"tinygpt/internal/weights"
)

// weightsCommand 在 JSON 检查点与二进制 .tgpt 之间转换，并核对两者等价。
//
//	go run . weights -in out/a.json -out out/a.tgpt -dtype f32
//	go run . weights -in out/a.tgpt -inspect
//	go run . weights -in out/a.tgpt -verify-against out/a.json
func weightsCommand(args []string) error {
	fs := flag.NewFlagSet("weights", flag.ContinueOnError)
	in := fs.String("in", "", "输入文件：JSON 检查点或 .tgpt")
	out := fs.String("out", "", "输出 .tgpt（省略则只读）")
	dtype := fs.String("dtype", "f32", "二进制权重宽度：f32 或 f64")
	note := fs.String("note", "", "写进头部的备注")
	verifyAgainst := fs.String("verify-against", "", "与指定 JSON 检查点比较参数与 logits")
	inspect := fs.Bool("inspect", false, "只打印头部信息")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *in == "" {
		return fmt.Errorf("-in is required")
	}
	if fs.NArg() != 0 {
		return fmt.Errorf("weights accepts flags only")
	}

	var (
		mdl          *model.GPT
		tk           *tokenizer.Tokenizer
		modelVersion int
	)
	if strings.EqualFold(filepath.Ext(*in), ".tgpt") {
		data, err := os.ReadFile(*in)
		if err != nil {
			return err
		}
		var h weights.Header
		mdl, tk, h, err = weights.Decode(data)
		if err != nil {
			return fmt.Errorf("decode %s: %w", *in, err)
		}
		modelVersion = h.ModelVersion
		fmt.Printf("file=%s format=%s v%d model_version=%d dtype=%s params=%d dim=%d layers=%d heads=%d vocab=%d bytes=%d\n",
			*in, h.Format, h.FormatVersion, h.ModelVersion, h.Dtype, h.Count,
			h.Config.Dim, h.Config.Layers, h.Config.Heads, h.Config.VocabSize, len(data))
	} else {
		loaded, loadedTok, err := training.LoadCheckpoint(*in)
		if err != nil {
			return err
		}
		mdl, tk = loaded, loadedTok
		modelVersion, err = modelVersionOf(*in)
		if err != nil {
			return err
		}
		fmt.Printf("file=%s model_version=%d params=%d dim=%d layers=%d heads=%d vocab=%d\n",
			*in, modelVersion, len(mdl.Parameters), mdl.Config.Dim, mdl.Config.Layers,
			mdl.Config.Heads, mdl.Config.VocabSize)
	}

	if *verifyAgainst != "" {
		ref, _, err := training.LoadCheckpoint(*verifyAgainst)
		if err != nil {
			return err
		}
		paramDiff, logitDiff, err := weights.Verify(ref, mdl, probeIDs(tk))
		if err != nil {
			return err
		}
		fmt.Printf("verify=%s vs %s param_max_diff=%.3e logit_max_diff=%.3e\n",
			*in, *verifyAgainst, paramDiff, logitDiff)
	}
	if *out == "" || *inspect {
		return nil
	}
	enc, err := weights.Encode(mdl, tk, modelVersion, *dtype, *note)
	if err != nil {
		return err
	}
	if err := os.WriteFile(*out, enc, 0644); err != nil {
		return err
	}
	fmt.Printf("wrote=%s dtype=%s bytes=%d\n", *out, *dtype, len(enc))
	return nil
}

func modelVersionOf(path string) (int, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return 0, err
	}
	var head struct {
		Version int `json:"version"`
	}
	if err := json.Unmarshal(data, &head); err != nil {
		return 0, err
	}
	return head.Version, nil
}

func probeIDs(tk *tokenizer.Tokenizer) []int {
	n := tk.Size()
	if n > 8 {
		n = 8
	}
	ids := make([]int, 0, n)
	for i := 0; i < n; i++ {
		ids = append(ids, i)
	}
	return ids
}
