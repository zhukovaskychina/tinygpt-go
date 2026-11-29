package main

import (
	"archive/zip"
	"os"
	"path/filepath"
	"testing"
)

func TestWorkbookReadsTitleAndContentWithoutStudentID(t *testing.T) {
	file := filepath.Join(t.TempDir(), "student.xlsx")
	f, err := os.Create(file)
	if err != nil {
		t.Fatal(err)
	}
	z := zip.NewWriter(f)
	for name, body := range map[string]string{
		"xl/sharedStrings.xml":     `<sst><si><t>title</t></si><si><t>content</t></si><si><t>student_id</t></si><si><t>春天来了</t></si></sst>`,
		"xl/worksheets/sheet1.xml": `<worksheet><sheetData><row><c r="B1" t="s"><v>2</v></c><c r="C1" t="s"><v>0</v></c><c r="D1" t="s"><v>1</v></c></row><row><c r="B2"><v>123456</v></c><c r="C2" t="s"><v>3</v></c><c r="D2" t="inlineStr"><is><t>春天来了，小草变绿了。</t></is></c></row></sheetData></worksheet>`,
	} {
		w, err := z.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = w.Write([]byte(body)); err != nil {
			t.Fatal(err)
		}
	}
	if err = z.Close(); err != nil {
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	rows, err := readWorkbook(file)
	if err != nil || len(rows) != 1 {
		t.Fatalf("rows=%v err=%v", rows, err)
	}
	if rows[0].Title != "春天来了" || rows[0].Content != "春天来了，小草变绿了。" {
		t.Fatalf("wrong fields: %+v", rows[0])
	}
}
