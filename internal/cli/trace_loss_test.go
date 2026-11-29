package cli

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
	"tinygpt/internal/autograd"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/loss"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestTraceLossMassesAndMaskedUser(t *testing.T) {
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "父"}
	answers := []string{"推导：甲在乙，问地：乙，比：是，否定：否；答案：是。", "推导：甲只能在乙地或丙地，问地：乙地，比：无，否定：是；答案：无法确定。"}
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：\n" + strings.Join(answers, ""))
	ex := dataset.DialogExample{Messages: []dataset.Message{{Role: "user", Content: answers[1]}, {Role: "assistant", Content: answers[0]}, {Role: "user", Content: "问"}, {Role: "assistant", Content: answers[1]}}}
	ids, mask, err := dataset.EncodeDialog(tok, p, ex)
	if err != nil {
		t.Fatal(err)
	}
	w, err := loss.TraceWeights(tok, ids, mask)
	if err != nil {
		t.Fatal(err)
	}
	total := 0.0
	for i, selected := range mask {
		if selected {
			if !autograd.Finite(w[i]) || w[i] <= 0 {
				t.Fatal("invalid supervised weight")
			}
			total += w[i]
		}
	}
	if math.Abs(total-1) > 1e-12 {
		t.Fatalf("total=%g", total)
	}
	// Each of two turns gets half of every field budget, independently of
	// content length. Locate only supervised starts, ignoring the user's lure.
	turn := 0
	for i := 0; i < len(ids); i++ {
		if !mask[i] || ids[i] == tokenizer.EOS {
			continue
		}
		start := i
		for i < len(ids) && mask[i] && ids[i] != tokenizer.EOS {
			i++
		}
		text := answers[turn]
		for _, spec := range []struct {
			prefix, content string
			mass            float64
		}{
			{"推导：", []string{"甲在乙", "甲只能在乙地或丙地"}[turn], .125},
			{strings.Split(text, "，问地：")[0] + "，问地：", []string{"乙", "乙地"}[turn], .075},
			{strings.Split(text, "，比：")[0] + "，比：", []string{"是", "无"}[turn], .1},
			{strings.Split(text, "，否定：")[0] + "，否定：", []string{"否", "是"}[turn], .075},
			{strings.Split(text, "；答案：")[0] + "；答案：", []string{"是", "无"}[turn], .075},
		} {
			prefix, _ := tok.Encode(spec.prefix)
			content, _ := tok.Encode(spec.content)
			sum := 0.0
			for k := range content {
				sum += w[start+len(prefix)+k]
			}
			if math.Abs(sum-spec.mass) > 1e-12 {
				t.Fatalf("turn%d %s mass=%g want%g", turn, spec.prefix, sum, spec.mass)
			}
		}
		turn++
	}
	if turn != 2 {
		t.Fatalf("turns=%d", turn)
	}
}

func TestTraceLossRejectsMalformedTargets(t *testing.T) {
	valid := "推导：甲在乙，问地：乙，比：是，否定：否；答案：是。"
	for _, text := range []string{
		"答案：是。", strings.Replace(valid, "甲在乙", "", 1), strings.Replace(valid, "问地：乙", "问地：", 1),
		strings.Replace(valid, "比：是", "比：无法确定", 1), strings.Replace(valid, "否定：否", "否定：无", 1),
		strings.Replace(valid, "甲在乙", "甲在乙，问地：乙", 1), strings.Replace(valid, "；答案：是。", "；答案： 是。", 1),
	} {
		tok := tokenizer.NewTokenizer(text + "\n是否无")
		ids, _ := tok.Encode(text + "\n")
		ids = append(ids, tokenizer.EOS)
		mask := make([]bool, len(ids))
		for i := range mask {
			mask[i] = true
		}
		if _, err := loss.TraceWeights(tok, ids, mask); err == nil {
			t.Fatalf("accepted %q", text)
		}
	}
}

func traceFixture(t *testing.T) continuationFixture {
	t.Helper()
	f := newContinuationFixture(t)
	p, err := dataset.LoadPersona(f.persona)
	if err != nil {
		t.Fatal(err)
	}
	var data bytes.Buffer
	vocab := p.Prefix() + "问：答：\n甲乙丙在只能或地比否定推导；答案是否无法确定。吗？"
	for i, label := range []string{"是", "否", "无法确定"} {
		fact := []string{"甲在乙", "甲在丙", "甲只能在乙或丙"}[i]
		text := fmt.Sprintf("推导：%s，问地：乙，比：%s，否定：否；答案：%s。", fact, []string{"是", "否", "无"}[i], label)
		json.NewEncoder(&data).Encode(dataset.DialogExample{ID: label, Category: "class", Messages: []dataset.Message{{Role: "user", Content: fact + "。甲在乙吗？"}, {Role: "assistant", Content: text}}})
	}
	writeContinuationFile(t, f.train, data.Bytes())
	tok := tokenizer.NewTokenizer(vocab)
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 4, Layers: 1, Fused: true}, 5)
	if err != nil {
		t.Fatal(err)
	}
	if err = training.SaveCheckpoint(f.base, m, tok); err != nil {
		t.Fatal(err)
	}
	return f
}

func TestTraceLossCLIAndExactResume(t *testing.T) {
	f := traceFixture(t)
	for _, args := range [][]string{
		{"-trace-loss-profile", "unknown"},
		{"-trace-loss-profile", "balanced-v1", "-decision-loss-share", "0.5"},
		{"-trace-loss-profile", "balanced-v1", "-final-answer-weight", "2"},
	} {
		if err := trainChatCommand(args); err == nil {
			t.Fatalf("accepted %v", args)
		}
	}
	extra := []string{"-final-answer-weight", "1", "-trace-loss-profile", "balanced-v1", "-save-state"}
	full, first, resumed := f.path("full.json"), f.path("first.json"), f.path("resumed.json")
	runContinuation(t, f.args(full, 4, extra...))
	runContinuation(t, f.args(first, 2, extra...))
	runContinuation(t, f.args(resumed, 2, append(extra, "-init", first, "-resume-state", first+".adam.json")...))
	for _, suffix := range []string{"", ".adam.json"} {
		if !bytes.Equal(readContinuationFile(t, full+suffix), readContinuationFile(t, resumed+suffix)) {
			t.Fatal("trace exact resume diverged")
		}
	}
	var envelope training.ChatTrainingEnvelope
	json.Unmarshal(readContinuationFile(t, first+".adam.json"), &envelope)
	if envelope.Version != training.ChatTrainingStateVersion {
		t.Fatalf("trace state version=%d", envelope.Version)
	}
	if err := trainChatCommand(f.args(f.path("mismatch.json"), 1, "-final-answer-weight", "1", "-init", first, "-resume-state", first+".adam.json")); err == nil {
		t.Fatal("trace moments accepted without profile")
	}
	// Changing only the envelope cannot convert profile-specific moments to v2.
	envelope.Version = 2
	raw, _ := json.Marshal(envelope)
	if _, err := training.DecodeChatTrainingState(raw); err == nil {
		t.Fatal("profile payload accepted as legacy version2")
	}
}

func TestTraceLossC7DecisionTrajectory(t *testing.T) {
	if os.Getenv("TINYGPT_COMPARE_TRACE_BINARY") == "" {
		t.Skip("set TINYGPT_COMPARE_TRACE_BINARY=1")
	}
	f := traceFixture(t)
	binary, err := filepath.Abs("out/tinygpt-v3-loss.exe")
	if err != nil {
		t.Fatal(err)
	}
	extra := []string{"-final-answer-weight", "1", "-decision-loss-share", "0.5", "-save-state"}
	old4, old2, new4, resumed := f.path("c7-full.json"), f.path("c7-first.json"), f.path("new-full.json"), f.path("new-resumed.json")
	for _, r := range []struct {
		out   string
		steps int
	}{{old4, 4}, {old2, 2}} {
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		output, runErr := exec.CommandContext(ctx, binary, append([]string{"train-chat"}, f.args(r.out, r.steps, extra...)...)...).CombinedOutput()
		cancel()
		if runErr != nil {
			t.Fatalf("C7 %v %s", runErr, output)
		}
	}
	runContinuation(t, f.args(new4, 4, extra...))
	runContinuation(t, f.args(resumed, 2, append(extra, "-init", old2, "-resume-state", old2+".adam.json")...))
	for _, p := range []string{new4, resumed} {
		if !bytes.Equal(readContinuationFile(t, old4), readContinuationFile(t, p)) {
			t.Fatal("default decision .5 changed C7 model trajectory")
		}
	}
	for _, p := range []string{new4, resumed} {
		if !bytes.Equal(readContinuationFile(t, old4+".adam.json"), readContinuationFile(t, p+".adam.json")) {
			t.Fatal("default state2 bytes or resumed moments changed")
		}
	}
}
