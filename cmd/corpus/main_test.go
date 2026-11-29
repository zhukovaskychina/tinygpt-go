package main

import "testing"

func TestGeneratedCorpusIncludesRequiredCorrectAnswers(t *testing.T) {
	records := buildRecords()
	want := map[string]string{"1+1等于几？": "2", "三角形内角之和是多少？": "180度", "红楼梦的作者是谁？": "曹雪芹"}
	for _, record := range records {
		if answer, ok := want[record.Question]; ok {
			if record.Answer != answer {
				t.Fatalf("%s: got %q want %q", record.Question, record.Answer, answer)
			}
			delete(want, record.Question)
		}
	}
	if len(want) != 0 {
		t.Fatalf("missing required questions: %v", want)
	}
	if len(records) < 2000 {
		t.Fatalf("corpus too small: %d", len(records))
	}
}

func TestArithmeticVariantsNeverCrossTrainAndEval(t *testing.T) {
	train, eval, _ := splitRecords(buildRecords())
	groups := map[string]bool{}
	for _, r := range train {
		groups[r.Group] = true
	}
	if len(eval) == 0 {
		t.Fatal("empty evaluation split")
	}
	for _, r := range eval {
		if groups[r.Group] {
			t.Fatalf("group leaked across splits: %s", r.Group)
		}
	}
}
