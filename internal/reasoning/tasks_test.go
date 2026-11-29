package reasoning

import "testing"

func TestCarriedAndDroppedObject(t *testing.T) {
	w := NewWorld()
	w.People["甲"] = "厨房"
	w.Places["苹果"] = "厨房"
	for _, a := range []Action{{Kind: "take", Person: "甲", Object: "苹果"}, {Kind: "move", Person: "甲", Place: "教室"}} {
		if err := w.Apply(a); err != nil {
			t.Fatal(err)
		}
	}
	if w.Where("苹果") != "教室" {
		t.Fatal("carried object did not move")
	}
	if err := w.Apply(Action{Kind: "drop", Person: "甲", Object: "苹果"}); err != nil {
		t.Fatal(err)
	}
	_ = w.Apply(Action{Kind: "move", Person: "甲", Place: "卧室"})
	if w.Where("苹果") != "教室" || w.Where("球") != Unknown {
		t.Fatal("drop/unknown violated")
	}
	if err := w.Apply(Action{Kind: "take", Person: "甲", Object: "苹果"}); err == nil {
		t.Fatal("illegal pickup accepted")
	}
}
func TestComparisonDirectionDisconnectedAndCycle(t *testing.T) {
	edges := []Edge{{"红球", "蓝球"}, {"蓝球", "黄球"}}
	for _, c := range []struct{ a, b, want string }{{"红球", "黄球", "是"}, {"黄球", "红球", "否"}, {"红球", "白球", Unknown}, {"红球", "红球", "否"}} {
		got, err := Compare(edges, c.a, c.b)
		if err != nil || got != c.want {
			t.Fatalf("%+v: %s %v", c, got, err)
		}
	}
	if _, err := Compare(append(edges, Edge{"黄球", "红球"}), "红球", "蓝球"); err == nil {
		t.Fatal("cycle accepted")
	}
}
func TestLocationEvidence(t *testing.T) {
	for _, c := range []struct {
		possible          []string
		excluded, q, want string
	}{{[]string{"厨房"}, "", "厨房", "是"}, {[]string{"厨房"}, "", "卧室", "否"}, {[]string{"厨房", "卧室"}, "", "厨房", Unknown}, {nil, "厨房", "卧室", Unknown}, {nil, "厨房", "厨房", "否"}, {[]string{"厨房", "卧室"}, "", "教室", "否"}} {
		if got := Locate(c.possible, c.excluded, c.q); got != c.want {
			t.Fatalf("%+v got %s", c, got)
		}
	}
}

func TestEntityRenamingAndChangedCondition(t *testing.T) {
	first, err := Compare([]Edge{{"甲", "乙"}, {"乙", "丙"}}, "甲", "丙")
	if err != nil {
		t.Fatal(err)
	}
	renamed, err := Compare([]Edge{{"书本", "苹果"}, {"苹果", "红球"}}, "书本", "红球")
	if err != nil || first != renamed || renamed != "是" {
		t.Fatal("renaming changed relation")
	}
	changed, err := Compare([]Edge{{"书本", "苹果"}, {"红球", "苹果"}}, "书本", "红球")
	if err != nil || changed != Unknown {
		t.Fatal("changed condition did not change label")
	}
	if Locate([]string{"厨房"}, "", "厨房") != "是" || Locate([]string{"厨房", "卧室"}, "", "厨房") != Unknown {
		t.Fatal("certainty contrast failed")
	}
}
