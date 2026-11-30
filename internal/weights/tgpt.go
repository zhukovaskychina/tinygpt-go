// Package weights 实现 Go 与 Python 共用的二进制权重容器 .tgpt。
//
// 设计目标：把 JSON 检查点里最容易膨胀的部分（浮点权重数组）改成二进制，
// 同时保留一份小的 JSON 头部，让词表、配置、版本号仍然人可读、可 diff。
//
//	偏移  长度  内容
//	0     4     magic "TGPT"
//	4     2     uint16 格式版本（当前 1），小端
//	6     2     uint16 flags：bit0 = ByteFallback
//	8     4     uint32 头部长度 H，小端
//	12    H     头部 JSON（UTF-8）
//	12+H  N*w   权重，按 NewGPT 的参数顺序，小端 float32 或 float64
//	末尾  4     uint32 CRC32（IEEE），覆盖它前面的全部字节
//
// 浮点用哪种宽度由 header.dtype 指定："f32" 或 "f64"。f64 与 JSON 检查点逐位等价；
// f32 体积减半但会损失精度，转换后必须用 Verify 对比 logits。
package weights

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"hash/crc32"
	"math"

	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const (
	Magic         = "TGPT"
	FormatVersion = 1

	flagByteFallback = 1 << 0
	headerFixedLen   = 12
	trailerLen       = 4
)

// Header 是 .tgpt 的头部，写进文件的是它的 JSON 编码。
type Header struct {
	Format        string       `json:"format"`
	FormatVersion int          `json:"format_version"`
	ModelVersion  int          `json:"model_version"`
	Config        model.Config `json:"config"`
	Vocabulary    string       `json:"vocabulary"`
	ByteFallback  bool         `json:"byte_fallback"`
	Dtype         string       `json:"dtype"`
	Count         int          `json:"count"`
	Note          string       `json:"note,omitempty"`
}

func widthOf(dtype string) (int, error) {
	switch dtype {
	case "f32":
		return 4, nil
	case "f64":
		return 8, nil
	}
	return 0, fmt.Errorf("unknown dtype %q: want f32 or f64", dtype)
}

// Encode 把模型与分词器编码成 .tgpt 字节。
func Encode(m *model.GPT, tok *tokenizer.Tokenizer, modelVersion int, dtype, note string) ([]byte, error) {
	if m == nil || tok == nil {
		return nil, fmt.Errorf("model and tokenizer are required")
	}
	if tok.Size() != m.Config.VocabSize {
		return nil, fmt.Errorf("tokenizer size %d != model vocab %d", tok.Size(), m.Config.VocabSize)
	}
	width, err := widthOf(dtype)
	if err != nil {
		return nil, err
	}
	h := Header{
		Format:        Magic,
		FormatVersion: FormatVersion,
		ModelVersion:  modelVersion,
		Config:        m.Config,
		Vocabulary:    string(tok.Chars),
		ByteFallback:  tok.ByteFallback,
		Dtype:         dtype,
		Count:         len(m.Parameters),
		Note:          note,
	}
	head, err := json.Marshal(h)
	if err != nil {
		return nil, err
	}
	total := headerFixedLen + len(head) + len(m.Parameters)*width + trailerLen
	buf := make([]byte, total)
	copy(buf[0:4], Magic)
	binary.LittleEndian.PutUint16(buf[4:6], FormatVersion)
	var flags uint16
	if tok.ByteFallback {
		flags |= flagByteFallback
	}
	binary.LittleEndian.PutUint16(buf[6:8], flags)
	binary.LittleEndian.PutUint32(buf[8:12], uint32(len(head)))
	copy(buf[headerFixedLen:], head)

	off := headerFixedLen + len(head)
	for _, p := range m.Parameters {
		if p == nil {
			return nil, fmt.Errorf("nil parameter")
		}
		if dtype == "f32" {
			binary.LittleEndian.PutUint32(buf[off:], math.Float32bits(float32(p.Data)))
			off += 4
			continue
		}
		binary.LittleEndian.PutUint64(buf[off:], math.Float64bits(p.Data))
		off += 8
	}
	binary.LittleEndian.PutUint32(buf[off:], crc32.ChecksumIEEE(buf[:off]))
	return buf, nil
}

// Decode 读回 .tgpt，并重建模型与分词器。
func Decode(data []byte) (*model.GPT, *tokenizer.Tokenizer, Header, error) {
	var h Header
	if len(data) < headerFixedLen+trailerLen {
		return nil, nil, h, fmt.Errorf("file too short: %d bytes", len(data))
	}
	if string(data[0:4]) != Magic {
		return nil, nil, h, fmt.Errorf("bad magic %q, want %q", data[0:4], Magic)
	}
	if v := binary.LittleEndian.Uint16(data[4:6]); v != FormatVersion {
		return nil, nil, h, fmt.Errorf("unsupported format version %d", v)
	}
	flags := binary.LittleEndian.Uint16(data[6:8])
	headLen := int(binary.LittleEndian.Uint32(data[8:12]))
	if headLen <= 0 || headerFixedLen+headLen+trailerLen > len(data) {
		return nil, nil, h, fmt.Errorf("invalid header length %d", headLen)
	}
	if err := json.Unmarshal(data[headerFixedLen:headerFixedLen+headLen], &h); err != nil {
		return nil, nil, h, fmt.Errorf("decode header: %w", err)
	}
	if h.Format != Magic || h.FormatVersion != FormatVersion {
		return nil, nil, h, fmt.Errorf("header/container version mismatch")
	}
	width, err := widthOf(h.Dtype)
	if err != nil {
		return nil, nil, h, err
	}
	payloadStart := headerFixedLen + headLen
	want := payloadStart + h.Count*width + trailerLen
	if len(data) != want {
		return nil, nil, h, fmt.Errorf("size mismatch: got %d want %d", len(data), want)
	}
	got := binary.LittleEndian.Uint32(data[len(data)-trailerLen:])
	if got != crc32.ChecksumIEEE(data[:len(data)-trailerLen]) {
		return nil, nil, h, fmt.Errorf("crc mismatch: file is corrupted")
	}

	tok, err := tokenizer.FromVocabulary(h.Vocabulary)
	if err != nil {
		return nil, nil, h, err
	}
	tok.ByteFallback = flags&flagByteFallback != 0 || h.ByteFallback
	cfg := h.Config
	if tok.Size() != cfg.VocabSize {
		return nil, nil, h, fmt.Errorf("vocabulary size %d != config vocab %d", tok.Size(), cfg.VocabSize)
	}
	// 与 JSON 检查点加载器保持同一套版本合同：1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU。
	if h.ModelVersion < 1 || h.ModelVersion > 4 {
		return nil, nil, h, fmt.Errorf("unsupported model version %d", h.ModelVersion)
	}
	if (h.ModelVersion == 4) != cfg.GELU {
		return nil, nil, h, fmt.Errorf("model version/activation mismatch: gelu=true requires version 4")
	}
	if h.ModelVersion == 1 && tok.ByteFallback || h.ModelVersion == 2 && !tok.ByteFallback {
		return nil, nil, h, fmt.Errorf("model version/tokenizer mode mismatch")
	}
	if h.ModelVersion != 4 && (h.ModelVersion == 3) != cfg.ALiBi {
		return nil, nil, h, fmt.Errorf("model version/position mode mismatch")
	}
	m, err := model.NewGPT(cfg, 0)
	if err != nil {
		return nil, nil, h, err
	}
	if len(m.Parameters) != h.Count {
		return nil, nil, h, fmt.Errorf("parameter count mismatch: model %d header %d", len(m.Parameters), h.Count)
	}
	off := payloadStart
	for _, p := range m.Parameters {
		if h.Dtype == "f32" {
			p.Data = float64(math.Float32frombits(binary.LittleEndian.Uint32(data[off:])))
			off += 4
			continue
		}
		p.Data = math.Float64frombits(binary.LittleEndian.Uint64(data[off:]))
		off += 8
	}
	for i, p := range m.Parameters {
		if !autograd.Finite(p.Data) {
			return nil, nil, h, fmt.Errorf("non-finite weight at index %d", i)
		}
	}
	return m, tok, h, nil
}

// Verify 比较两个模型：参数最大绝对差，以及在给定输入上的 logits 最大绝对差。
func Verify(a, b *model.GPT, probe []int) (paramDiff, logitDiff float64, err error) {
	if len(a.Parameters) != len(b.Parameters) {
		return 0, 0, fmt.Errorf("parameter count differs: %d vs %d", len(a.Parameters), len(b.Parameters))
	}
	for i := range a.Parameters {
		if d := math.Abs(a.Parameters[i].Data - b.Parameters[i].Data); d > paramDiff {
			paramDiff = d
		}
	}
	if len(probe) == 0 {
		return paramDiff, 0, nil
	}
	la, err := a.Forward(&autograd.Tape{}, probe)
	if err != nil {
		return 0, 0, err
	}
	lb, err := b.Forward(&autograd.Tape{}, probe)
	if err != nil {
		return 0, 0, err
	}
	if len(la) != len(lb) {
		return 0, 0, fmt.Errorf("logit rows differ")
	}
	for i := range la {
		if len(la[i]) != len(lb[i]) {
			return 0, 0, fmt.Errorf("logit width differs at %d", i)
		}
		for j := range la[i] {
			if d := math.Abs(la[i][j].Data - lb[i][j].Data); d > logitDiff {
				logitDiff = d
			}
		}
	}
	return paramDiff, logitDiff, nil
}
