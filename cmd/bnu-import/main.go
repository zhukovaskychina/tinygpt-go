// 从北师大公开的 XLSX 中提取作文。只用 Go 标准库，不修改原始工作簿。
package main

import (
	"archive/zip"
	"crypto/sha256"
	"encoding/json"
	"encoding/xml"
	"flag"
	"fmt"
	"html"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
)

type xmlText struct {
	Text string `xml:"t"`
	Runs []struct {
		Text string `xml:"t"`
	} `xml:"r"`
}

func (x xmlText) String() string {
	var s strings.Builder
	s.WriteString(x.Text)
	for _, r := range x.Runs {
		s.WriteString(r.Text)
	}
	return s.String()
}

type cell struct {
	Ref    string  `xml:"r,attr"`
	Type   string  `xml:"t,attr"`
	Value  string  `xml:"v"`
	Inline xmlText `xml:"is"`
}
type essay struct {
	Title   string `json:"title"`
	Content string `json:"content"`
	Grade   string `json:"grade,omitempty"`
	Source  string `json:"source"`
}

const source = "https://aic-fe.bnu.edu.cn/cgzs/kfsj/xxszskszw/index.html"

func readWorkbook(path string) ([]essay, error) {
	z, err := zip.OpenReader(path)
	if err != nil {
		return nil, err
	}
	defer z.Close()
	read := func(name string) ([]byte, error) {
		for _, f := range z.File {
			if f.Name == name {
				r, err := f.Open()
				if err != nil {
					return nil, err
				}
				defer r.Close()
				return io.ReadAll(r)
			}
		}
		return nil, fmt.Errorf("missing XLSX part %s", name)
	}
	sharedData, err := read("xl/sharedStrings.xml")
	if err != nil {
		return nil, err
	}
	var shared struct {
		Items []xmlText `xml:"si"`
	}
	if err = xml.Unmarshal(sharedData, &shared); err != nil {
		return nil, err
	}
	data, err := read("xl/worksheets/sheet1.xml")
	if err != nil {
		return nil, err
	}
	var sheet struct {
		Rows []struct {
			Cells []cell `xml:"c"`
		} `xml:"sheetData>row"`
	}
	if err = xml.Unmarshal(data, &sheet); err != nil {
		return nil, err
	}
	if len(sheet.Rows) == 0 {
		return nil, fmt.Errorf("empty worksheet")
	}
	value := func(c cell) (string, error) {
		if c.Type == "s" {
			i, err := strconv.Atoi(c.Value)
			if err != nil || i < 0 || i >= len(shared.Items) {
				return "", fmt.Errorf("invalid shared-string index %q", c.Value)
			}
			return shared.Items[i].String(), nil
		}
		if c.Type == "inlineStr" {
			return c.Inline.String(), nil
		}
		return c.Value, nil
	}
	headers := map[string]string{}
	for _, c := range sheet.Rows[0].Cells {
		v, err := value(c)
		if err != nil {
			return nil, err
		}
		headers[strings.TrimRight(c.Ref, "0123456789")] = strings.TrimSpace(v)
	}
	var result []essay
	for _, row := range sheet.Rows[1:] {
		var e essay
		e.Source = source
		for _, c := range row.Cells {
			name := headers[strings.TrimRight(c.Ref, "0123456789")]
			if name != "title" && name != "content" && name != "gradeid" {
				continue
			}
			v, err := value(c)
			if err != nil {
				return nil, err
			}
			switch name {
			case "title":
				e.Title = v
			case "content":
				e.Content = v
			case "gradeid":
				e.Grade = v
			}
		}
		if e.Title != "" && e.Content != "" {
			result = append(result, e)
		}
	}
	return result, nil
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
func run() error {
	input := flag.String("input", "data/external/bnu/student.xlsx", "official workbook")
	dir := flag.String("out", "data/essays", "output directory")
	flag.Parse()
	rows, err := readWorkbook(*input)
	if err != nil {
		return err
	}
	if err = os.MkdirAll(*dir, 0755); err != nil {
		return err
	}
	tags := regexp.MustCompile(`<[^>]*>`)
	clean := func(s string) string {
		return strings.Join(strings.Fields(tags.ReplaceAllString(html.UnescapeString(s), "")), "")
	}
	seen := map[[32]byte]bool{}
	train, eval, short := 0, 0, 0
	var trainText, evalText, shortText, jsonl strings.Builder
	for _, e := range rows {
		e.Title = clean(e.Title)
		e.Content = clean(e.Content)
		n := len([]rune(e.Content))
		if n < 40 || n > 2000 || len([]rune(e.Title)) > 80 {
			continue
		}
		key := sha256.Sum256([]byte(e.Content))
		if seen[key] {
			continue
		}
		seen[key] = true
		line := "题目：" + strings.TrimRight(e.Title, "。！？!?") + "。正文：" + e.Content + "\n"
		if key[0]%10 == 0 {
			evalText.WriteString(line)
			eval++
		} else {
			trainText.WriteString(line)
			train++
			if n <= 180 && short < 128 {
				shortText.WriteString(line)
				short++
			}
		}
		encoded, err := json.Marshal(e)
		if err != nil {
			return err
		}
		jsonl.Write(encoded)
		jsonl.WriteByte('\n')
	}
	for name, text := range map[string]string{"bnu_train.txt": trainText.String(), "bnu_eval.txt": evalText.String(), "bnu_short.txt": shortText.String(), "bnu.jsonl": jsonl.String()} {
		if err = os.WriteFile(filepath.Join(*dir, name), []byte(text), 0644); err != nil {
			return err
		}
	}
	manifest := map[string]interface{}{"source": source, "source_rows": len(rows), "train": train, "eval": eval, "short_subset": short, "filter": "40..2000 Unicode code points; remove HTML/whitespace; deduplicate exact content; content-hash heldout split", "quality": "mechanically cleaned, not manually graded or corrected", "usage": "teaching/research only; retain required BNU attribution", "excluded_metadata": []string{"id", "student_id", "classid", "create_time"}}
	encoded, err := json.MarshalIndent(manifest, "", "  ")
	if err != nil {
		return err
	}
	if err = os.WriteFile(filepath.Join(*dir, "bnu_manifest.json"), encoded, 0644); err != nil {
		return err
	}
	fmt.Println(string(encoded))
	return nil
}
