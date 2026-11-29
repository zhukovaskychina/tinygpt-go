// 生成可核对的小学问答语料；不调用大模型、不依赖第三方包。
package main

import (
	"encoding/json"
	"fmt"
	"hash/fnv"
	"os"
	"path/filepath"
	"strings"
)

type record struct {
	Group    string `json:"group"`
	Question string `json:"question"`
	Answer   string `json:"answer"`
	Source   string `json:"source"`
	Starter  bool   `json:"starter"`
}

func buildRecords() []record {
	var result []record
	addMath := func(group, expression, spoken string, answer int, starter bool) {
		for i, q := range []string{expression + "等于几？", "请计算" + expression + "。", spoken + "等于多少？"} {
			result = append(result, record{group, q, fmt.Sprint(answer), "local/exact-integer-generator", starter && i == 0})
		}
	}
	for a := 0; a <= 20; a++ {
		for b := 0; b <= 20; b++ {
			addMath(fmt.Sprintf("add/%d/%d", a, b), fmt.Sprintf("%d+%d", a, b), fmt.Sprintf("%d加%d", a, b), a+b, a <= 3 && b <= 3)
			if a >= b {
				addMath(fmt.Sprintf("sub/%d/%d", a, b), fmt.Sprintf("%d-%d", a, b), fmt.Sprintf("%d减%d", a, b), a-b, a <= 3 && b <= 3)
			}
		}
	}
	for a := 1; a <= 9; a++ {
		for b := 1; b <= 9; b++ {
			addMath(fmt.Sprintf("mul/%d/%d", a, b), fmt.Sprintf("%d×%d", a, b), fmt.Sprintf("%d乘%d", a, b), a*b, a <= 3 && b <= 3)
			addMath(fmt.Sprintf("div/%d/%d", a*b, b), fmt.Sprintf("%d÷%d", a*b, b), fmt.Sprintf("%d除以%d", a*b, b), a, a <= 3 && b <= 3)
		}
	}
	// 基础事实用自己的简短问答表述，不复制教材段落。
	facts := [][2]string{
		{"三角形内角之和是多少？", "180度"},
		{"三角形内角和是多少？", "180度"},
		{"三角形有几条边？", "3条"},
		{"正方形有几条边？", "4条"},
		{"正方形有几个直角？", "4个"},
		{"长方形有几个直角？", "4个"},
		{"直角是多少度？", "90度"},
		{"平角是多少度？", "180度"},
		{"周角是多少度？", "360度"},
		{"等边三角形的三条边一样长吗？", "一样长"},
		{"1米等于多少厘米？", "100厘米"},
		{"1千米等于多少米？", "1000米"},
		{"1千克等于多少克？", "1000克"},
		{"1小时等于多少分钟？", "60分钟"},
		{"1分钟等于多少秒？", "60秒"},
		{"一天有多少小时？", "24小时"},
		{"一周有多少天？", "7天"},
		{"一年有多少个月？", "12个月"},
		{"红楼梦的作者是谁？", "曹雪芹"},
		{"《红楼梦》的作者是谁？", "曹雪芹"},
		{"西游记的作者是谁？", "吴承恩"},
		{"三国演义的作者是谁？", "罗贯中"},
		{"水浒传的作者通常认为是谁？", "施耐庵"},
		{"静夜思的作者是谁？", "李白"},
		{"春晓的作者是谁？", "孟浩然"},
		{"太阳是一颗恒星吗？", "是"},
		{"地球是一颗行星吗？", "是"},
		{"月球是地球的天然卫星吗？", "是"},
		{"标准大气压下水的沸点是多少摄氏度？", "100摄氏度"},
		{"一年通常分为哪四个季节？", "春夏秋冬"},
	}
	for i, f := range facts {
		result = append(result, record{fmt.Sprintf("fact/%d", i), f[0], f[1], "local/authored-elementary-facts", true})
	}
	return result
}

func splitRecords(records []record) (train, eval, starter []record) {
	for _, r := range records {
		h := fnv.New32a()
		_, _ = h.Write([]byte(r.Group))
		// 事实与入门题用于演示记忆；其余算术题按题组留出 10%，同题改写不跨集合。
		heldOut := !strings.HasPrefix(r.Group, "fact/") && !r.Starter && h.Sum32()%10 == 0
		// 所有入门算术组的三个改写都留在训练集。
		for _, s := range records {
			if s.Group == r.Group && s.Starter {
				heldOut = false
				break
			}
		}
		if heldOut {
			eval = append(eval, r)
		} else {
			train = append(train, r)
		}
		if r.Starter {
			starter = append(starter, r)
		}
	}
	return
}

func writeSet(dir, name string, records []record) error {
	var text, jsonl strings.Builder
	for _, r := range records {
		fmt.Fprintf(&text, "问：%s答：%s。\n", r.Question, r.Answer)
		data, err := json.Marshal(r)
		if err != nil {
			return err
		}
		jsonl.Write(data)
		jsonl.WriteByte('\n')
	}
	if err := os.WriteFile(filepath.Join(dir, name+".txt"), []byte(text.String()), 0644); err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(dir, name+".jsonl"), []byte(jsonl.String()), 0644)
}

func main() {
	if err := generate(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
func generate() error {
	dir := "data/elementary"
	if err := os.MkdirAll(dir, 0755); err != nil {
		return err
	}
	train, eval, starter := splitRecords(buildRecords())
	for _, set := range []struct {
		name string
		rows []record
	}{{"train", train}, {"eval", eval}, {"starter", starter}} {
		if err := writeSet(dir, set.name, set.rows); err != nil {
			return err
		}
		fmt.Printf("%s=%d\n", set.name, len(set.rows))
	}
	return nil
}
