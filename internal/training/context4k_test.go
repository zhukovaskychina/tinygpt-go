package training

import (
	"math"
	"os"
	"runtime"
	"testing"
	"time"
	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
	"tinygpt/internal/optim"
	"tinygpt/internal/tokenizer"
)

// 显式 opt-in，避免每次基础数学测试都分配长序列的注意力缓存。
func TestContext4096ForwardBackward(t *testing.T) {
	if os.Getenv("TINYGPT_TEST_4K") != "1" {
		t.Skip("set TINYGPT_TEST_4K=1 to run the real 4096-token check")
	}
	m, err := model.NewGPT(model.Config{VocabSize: 5, Context: 4096, Dim: 16, Heads: 4, Layers: 1, Fused: true}, 42)
	if checkpoint := os.Getenv("TINYGPT_TEST_CHECKPOINT"); checkpoint != "" {
		m, _, err = LoadCheckpoint(checkpoint)
	}
	if err != nil {
		t.Fatal(err)
	}
	input := make([]int, 4096)
	for i := range input {
		input[i] = 2 + i%(m.Config.VocabSize-2)
	}
	input[0] = tokenizer.BOS
	tape := &autograd.Tape{}
	start := time.Now()
	logits, err := m.Forward(tape, input)
	if err != nil {
		t.Fatal(err)
	}
	if len(logits) != 4096 {
		t.Fatal("input was truncated")
	}
	forwardTime := time.Since(start)
	var memory runtime.MemStats
	runtime.ReadMemStats(&memory)
	// 只对最后一个位置求损失；最早位置有梯度说明跨越了整个4096窗口。
	loss := tape.CrossEntropy(logits[4095], tokenizer.EOS)
	start = time.Now()
	tape.Backward(loss)
	backwardTime := time.Since(start)
	if !autograd.Finite(loss.Data) {
		t.Fatal("non-finite loss")
	}
	for _, p := range m.Parameters {
		if !autograd.Finite(p.Grad) {
			t.Fatal("non-finite gradient")
		}
	}
	firstGrad, lastGrad := 0.0, 0.0
	for c := range m.Position[0] {
		firstGrad = math.Hypot(firstGrad, m.Position[0][c].Grad)
		lastGrad = math.Hypot(lastGrad, m.Position[4095][c].Grad)
	}
	if firstGrad == 0 || lastGrad == 0 {
		t.Fatal("last-token loss did not reach both ends of the context")
	}
	if err := optim.NewAdam(m.Parameters, .001).Step(); err != nil {
		t.Fatal(err)
	}
	t.Logf("tokens=4096 dim=%d layers=%d forward=%s backward=%s heap_after_forward=%.1fMiB loss=%.6f earliest_position_gradient_norm=%g", m.Config.Dim, m.Config.Layers, forwardTime, backwardTime, float64(memory.HeapAlloc)/(1024*1024), loss.Data, firstGrad)
}
