package data

import "testing"

// 数值比较课程用 大于/小于/相等 作答案标签，走的是与大小题相同的 proof 协议。
// 这里锁住两件事：标签被接受，分隔符必须写成 "；答案："（训练器的答案段权重依赖它）。
func TestParseReasonAnswerAcceptsNumericLabels(t *testing.T) {
	for _, label := range []string{"大于", "小于", "相等"} {
		text := "推导：56是两位数，2是一位数，位数多的数大，所以2小于56；答案：" + label + "。"
		got, err := ParseReasonAnswer(text)
		if err != nil {
			t.Fatalf("%s: %v", label, err)
		}
		if got != label {
			t.Fatalf("%s: got %q", label, got)
		}
	}
	if _, err := ParseReasonAnswer("推导：4和4都是一位数，两个数相等。答案：相等。"); err == nil {
		t.Fatal("缺少 ；答案： 分隔符时应报错")
	}
}

// 数字比较与算术课程的每一条目标都必须能被评测端解析，且解析结果等于 answer 字段。
func TestNumericTargetsParse(t *testing.T) {
	for _, name := range []string{
		"data/numeric-compare/v1/d1-train.proof.jsonl",
		"data/numeric-compare/v1/d2-train.proof.jsonl",
		"data/numeric-compare/v1/d3-train.proof.jsonl",
		"data/arithmetic-two-digit/v1/a0-train.proof.jsonl",
		"data/arithmetic-two-digit/v1/a1-train.proof.jsonl",
		"data/arithmetic-two-digit/v1/a2-train.proof.jsonl",
		"data/arithmetic-two-digit/v1/s0-train.proof.jsonl",
		"data/arithmetic-two-digit/v1/s1-train.proof.jsonl",
		"data/arithmetic-two-digit/v1/s2-train.proof.jsonl",
		"data/arithmetic/v1/a1-train.proof.jsonl",
		"data/arithmetic/v1/a2-train.proof.jsonl",
		"data/arithmetic/v1/s1-train.proof.jsonl",
		"data/arithmetic/v1/s2-train.proof.jsonl",
		"data/arithmetic/v1/m1-train.proof.jsonl",
		"data/sorting/v1/o1-train.sorting.jsonl",
		"data/sorting/v1/o2-train.sorting.jsonl",
		"data/sorting/v1/o3-train.sorting.jsonl",
		"data/sorting/v1/o4-train.sorting.jsonl",
	} {
		rows, err := ReadJSONL[DialogExample](name)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if len(rows) == 0 {
			t.Fatalf("%s: empty", name)
		}
		for _, row := range rows {
			want := row.Answer
			got, err := ParseReasonAnswer(row.Messages[1].Content)
			if err != nil {
				t.Fatalf("%s %s: %v", name, row.ID, err)
			}
			if got != want {
				t.Fatalf("%s %s: parsed %q, want %q", name, row.ID, got, want)
			}
		}
	}
}

// 方程课程走 -answer-format equation，答案字段必须是 x=N。
func TestEquationTargetsParse(t *testing.T) {
	for _, name := range []string{
		"data/equations/v1/e1-train.equation.jsonl",
		"data/equations/v1/e2-train.equation.jsonl",
		"data/equations/v1/e3-train.equation.jsonl",
		"data/equations/v1/e4-train.equation.jsonl",
		"data/equations/v1/e5-train.equation.jsonl",
	} {
		rows, err := ReadJSONL[DialogExample](name)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if len(rows) == 0 {
			t.Fatalf("%s: empty", name)
		}
		for _, row := range rows {
			got, err := ParseEquationAnswer(row.Messages[1].Content)
			if err != nil {
				t.Fatalf("%s %s: %v", name, row.ID, err)
			}
			if got != row.Answer {
				t.Fatalf("%s %s: parsed %q, want %q", name, row.ID, got, row.Answer)
			}
		}
	}
}

// L0 的实体/关系课程用 direct 协议（`答案：X。`），因为它们是抽取题，不该编造推导链。
func TestL0DirectTargetsParse(t *testing.T) {
	for _, name := range []string{
		"data/l0-entities/v1/t01-train.jsonl",
		"data/l0-entities/v1/t02-train.jsonl",
		"data/l0-entities/v1/t03-train.jsonl",
		"data/l0-entities/v1/t04-train.jsonl",
	} {
		rows, err := ReadJSONL[DialogExample](name)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if len(rows) == 0 {
			t.Fatalf("%s: empty", name)
		}
		for _, row := range rows {
			got, err := ParseDirectReasonAnswer(row.Messages[1].Content)
			if err != nil {
				t.Fatalf("%s %s: %v", name, row.ID, err)
			}
			if got != row.Answer {
				t.Fatalf("%s %s: parsed %q, want %q", name, row.ID, got, row.Answer)
			}
		}
	}
}
