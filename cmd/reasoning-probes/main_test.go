package main

import (
	"encoding/json"
	"testing"
)

func TestSemanticsPreservingProbe(t *testing.T) {
	var row map[string]json.RawMessage
	json.Unmarshal([]byte(`{"id":"a","task":"size","question":"甲球比乙球大。甲球比乙球大吗？","answer":"是","group":"g","facts":["甲球比乙球大。"],"messages":[{"role":"user","content":"甲球比乙球大。甲球比乙球大吗？"},{"role":"assistant","content":"答案：是。"}],"proof_depth":1}`), &row)
	got, err := transform(row, "renamed", 1)
	if err != nil {
		t.Fatal(err)
	}
	if readString(got, "question") != "乙球比丙球大。乙球比丙球大吗？" || readString(got, "answer") != "是" || readString(got, "group") != "g" || readString(got, "parent_id") != "a" {
		t.Fatalf("bad rename: %s", got["question"])
	}
	prefix, err := transform(row, "prefix", 4)
	if err != nil {
		t.Fatal(err)
	}
	if readString(prefix, "question") != "请问，请问，请问，请问，甲球比乙球大。甲球比乙球大吗？" || readString(prefix, "answer") != "是" {
		t.Fatal("prefix changed semantics")
	}
	if readString(row, "question") != "甲球比乙球大。甲球比乙球大吗？" {
		t.Fatal("source mutated")
	}
	if _, err = transform(row, "bad", 1); err == nil {
		t.Fatal("bad variant accepted")
	}
}
