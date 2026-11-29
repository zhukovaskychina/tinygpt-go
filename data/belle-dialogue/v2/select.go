//go:build ignore

// Standalone offline selector; does not change the model or production code.
package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"unicode"
	"unicode/utf8"
)

const revision = "dc32eb8955e10ae1cd4189a50a566ef8f8254a65"
const expectedHash = "45cd6505d320e6ecb09801ffdb7103809c6ab41fed26e2d514d30469614ea2cc"
const selectorVersion = "belle-short-v2-child-candidates"

type rawRow struct {
	Instruction string `json:"instruction"`
	Input       string `json:"input"`
	Output      string `json:"output"`
}
type message struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}
type record struct {
	ID        string    `json:"id"`
	Category  string    `json:"category"`
	Messages  []message `json:"messages"`
	Source    string    `json:"source"`
	Revision  string    `json:"source_revision"`
	SourceRow int       `json:"source_row_zero_based"`
	Group     string    `json:"conversation_group"`
	Turns     int       `json:"turns"`
	Runes     int       `json:"content_runes"`
	Followups int       `json:"followup_signal_count"`
	Review    string    `json:"review_status"`
}

var markers = regexp.MustCompile(`(?m)^[\t ]*(Human|Assistant)[\t ]*[:：][\t ]*`)
var identity = []string{"我叫", "我是", "我的名字", "我今年", "我爸爸", "我妈妈", "我的孩子", "我老公", "我老婆", "我的工作", "作为一个", "作为一名", "作为AI", "作为人工智能", "ChatGPT", "OpenAI", "语言模型", "人工智能助手", "已经帮你", "已经为你", "我现在在", "我住在"}
var topics = []string{"股票", "基金", "贷款", "投资", "税务", "法律", "起诉", "诊断", "处方", "治疗", "怀孕", "性爱", "色情", "自杀", "赌博", "区块链", "Python", "Java", "SQL", "C++", "编程", "代码", "API", "算法", "神经网络", "人工智能", "微积分", "线性代数", "大学", "公司", "老板", "客户", "简历", "面试", "商业", "健身房", "减肥", "恐怖", "恋爱", "男朋友", "女朋友", "结婚", "婚姻", "量子", "哲学", "心理咨询"}
var live = []string{"今天天气", "实时", "最新消息", "现在几点", "帮我打开", "帮我发送", "替我预订", "帮我预订"}
var childTopics = []string{"学校", "上学", "同学", "老师", "作业", "课堂", "课间", "语文", "数学", "英语", "学习", "读书", "阅读", "课文", "故事", "童话", "动物", "小猫", "小狗", "小鸟", "兔子", "小兔", "蝴蝶", "花朵", "树叶", "春天", "夏天", "秋天", "冬天", "季节", "公园", "操场", "游戏", "画画", "绘画", "唱歌", "跳舞", "运动", "足球", "篮球", "乒乓球", "羽毛球", "跳绳", "跑步", "游泳", "蔬菜", "水果", "苹果", "香蕉", "早餐", "午餐", "晚餐", "礼貌", "朋友", "帮助", "分享", "开心", "难过", "害怕", "勇敢", "生日", "节日", "春节", "中秋", "端午", "环保", "垃圾", "节约", "太阳", "月亮", "星星", "地球", "大自然", "绕口令", "谜语"}
var rejectExtra = []string{"天气", "新闻", "最近上映", "热门电影", "最近有什么", "排行榜", "播放", "打开", "发送", "预订", "预约", "下载", "安装", "备份", "驱动器", "产品", "商品", "市场", "营销", "机器人", "企业", "管理", "经济", "医疗", "瑜伽", "焦虑", "心理", "抑郁", "信仰", "宗教", "五言", "七言", "绝句", "藏头", "评分", "生物学", "化学", "物理学", "赚钱", "减脂", "诊疗", "性格测试", "星座", "占卜", "彩票", "恐怖片"}
var signals = []string{"那", "它", "这个", "这些", "这种", "刚才", "上面", "之前", "接着", "继续", "再", "还有", "你说", "听起来", "这样", "那么"}

func digest(s string) string { h := sha256.Sum256([]byte(s)); return hex.EncodeToString(h[:]) }
func has(s string, terms []string) bool {
	for _, t := range terms {
		if strings.Contains(s, t) {
			return true
		}
	}
	return false
}
func clean(s string) string { return strings.TrimSpace(strings.ReplaceAll(s, "\r\n", "\n")) }
func norm(s string) string  { return strings.Join(strings.Fields(s), "") }
func isFollowup(s string) bool {
	for _, prefix := range signals {
		if strings.HasPrefix(s, prefix) {
			return true
		}
	}
	return has(s, []string{"你刚才", "前面提到", "再给", "再说", "举个例子"})
}
func repeated(s string) bool {
	r := []rune(s)
	for n := 2; n <= 8; n++ {
		for i := 0; i+3*n <= len(r); i++ {
			if string(r[i:i+n]) == string(r[i+n:i+2*n]) && string(r[i:i+n]) == string(r[i+2*n:i+3*n]) {
				return true
			}
		}
	}
	return false
}
func parse(row rawRow) ([]message, error) {
	if strings.TrimSpace(row.Input) != "" {
		return nil, fmt.Errorf("nonempty_input")
	}
	s := clean(row.Instruction)
	locs := markers.FindAllStringSubmatchIndex(s, -1)
	if len(locs) == 0 || strings.TrimSpace(s[:locs[0][0]]) != "" {
		return nil, fmt.Errorf("role_parse")
	}
	msgs := []message{}
	for i, p := range locs {
		end := len(s)
		if i+1 < len(locs) {
			end = locs[i+1][0]
		}
		role := "user"
		if s[p[2]:p[3]] == "Assistant" {
			role = "assistant"
		}
		content := clean(s[p[1]:end])
		if i == len(locs)-1 && role == "assistant" && content == "" {
			continue
		}
		if content == "" || (len(msgs)%2 == 0) != (role == "user") {
			return nil, fmt.Errorf("role_alternation")
		}
		msgs = append(msgs, message{role, content})
	}
	if len(msgs)%2 != 1 || clean(row.Output) == "" {
		return nil, fmt.Errorf("last_user")
	}
	msgs = append(msgs, message{"assistant", clean(row.Output)})
	return msgs, nil
}
func qualify(msgs []message, maxRunes int) (int, int, string) {
	turns := len(msgs) / 2
	if turns < 2 || turns > 4 {
		return 0, 0, "turn_count"
	}
	total, han, letters, followups := 0, 0, 0, 0
	childTopic := false
	seenAnswers := map[string]bool{}
	for i, m := range msgs {
		n := utf8.RuneCountInString(m.Content)
		if n < 2 || n > 100 {
			return 0, 0, "message_length"
		}
		if strings.Contains(m.Content, "\uFFFD") || has(m.Content, []string{"Human:", "Assistant:", "```", "http://", "https://", "<html", "<script"}) {
			return 0, 0, "encoding_or_markup"
		}
		if has(m.Content, topics) {
			return 0, 0, "topic_filter"
		}
		if has(m.Content, rejectExtra) {
			return 0, 0, "child_scope_filter"
		}
		if has(m.Content, childTopics) {
			childTopic = true
		}
		if strings.ContainsAny(m.Content, "\n\r") {
			return 0, 0, "multiline_message"
		}
		if has(m.Content, live) {
			return 0, 0, "live_or_action_claim"
		}
		if m.Role == "assistant" {
			if has(m.Content, identity) {
				return 0, 0, "assistant_identity"
			}
			if strings.ContainsAny(m.Content, "\n\r") {
				return 0, 0, "multiline_answer"
			}
			if repeated(m.Content) || seenAnswers[norm(m.Content)] {
				return 0, 0, "repetition"
			}
			seenAnswers[norm(m.Content)] = true
		} else if i >= 2 && isFollowup(m.Content) {
			followups++
		}
		for _, r := range m.Content {
			if unicode.Is(unicode.Han, r) {
				han++
			}
			if unicode.IsLetter(r) {
				letters++
			}
		}
		total += n
	}
	if total > maxRunes {
		return 0, 0, "dialogue_length"
	}
	if letters == 0 || float64(han)/float64(letters) < 0.8 {
		return 0, 0, "chinese_ratio"
	}
	if followups == 0 {
		return 0, 0, "no_followup_signal"
	}
	if !childTopic {
		return 0, 0, "no_child_topic"
	}
	return total, followups, ""
}
func main() {
	source := flag.String("source", "", "immutable upstream JSONL")
	out := flag.String("out", "", "new output directory (must not exist)")
	limit := flag.Int("limit", 5000, "maximum selected conversation groups")
	maxRunes := flag.Int("max-runes", 300, "maximum dialogue content runes (not model token budget)")
	flag.Parse()
	if err := run(*source, *out, *limit, *maxRunes); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
func run(source, out string, limit, maxRunes int) error {
	if source == "" || out == "" || limit < 10 || maxRunes < 50 {
		return fmt.Errorf("invalid flags")
	}
	if _, err := os.Stat(out); err == nil {
		return fmt.Errorf("refusing to overwrite existing output: %s", out)
	} else if !os.IsNotExist(err) {
		return err
	}
	f, err := os.Open(source)
	if err != nil {
		return err
	}
	defer f.Close()
	h := sha256.New()
	if _, err = io.Copy(h, f); err != nil {
		return err
	}
	sourceHash := hex.EncodeToString(h.Sum(nil))
	if sourceHash != expectedHash {
		return fmt.Errorf("upstream SHA256 mismatch")
	}
	if _, err = f.Seek(0, 0); err != nil {
		return err
	}
	dec := json.NewDecoder(bufio.NewReaderSize(f, 1<<20))
	counts := map[string]int{}
	groups := map[string]record{}
	rows := 0
	for {
		var raw rawRow
		if err = dec.Decode(&raw); err == io.EOF {
			break
		} else if err != nil {
			return fmt.Errorf("row %d: %w", rows, err)
		}
		index := rows
		rows++
		msgs, e := parse(raw)
		if e != nil {
			counts[e.Error()]++
			continue
		}
		n, k, why := qualify(msgs, maxRunes)
		if why != "" {
			counts[why]++
			continue
		}
		counts["qualified_rows"]++
		group := digest(norm(msgs[0].Content) + "\x00" + norm(msgs[1].Content))
		r := record{ID: "belle-" + group[:20], Category: "short-multiturn", Messages: msgs, Source: "BelleGroup/multiturn_chat_0.8M", Revision: revision, SourceRow: index, Group: group, Turns: len(msgs) / 2, Runes: n, Followups: k, Review: "automatic-candidate-not-human-verified"}
		old, ok := groups[group]
		if !ok || r.Turns > old.Turns || (r.Turns == old.Turns && r.Runes < old.Runes) {
			groups[group] = r
		}
	}
	selected := make([]record, 0, len(groups))
	for _, r := range groups {
		selected = append(selected, r)
	}
	// Hash order, not source order, makes selection reproducible without favoring early topics.
	sort.Slice(selected, func(i, j int) bool {
		return digest("select-20261128/"+selected[i].Group) < digest("select-20261128/"+selected[j].Group)
	})
	eligible := len(selected)
	if len(selected) > limit {
		selected = selected[:limit]
	}
	if len(selected) < 100 {
		return fmt.Errorf("only %d groups qualified", len(selected))
	}
	if err = os.MkdirAll(out, 0755); err != nil {
		return err
	}
	devN, holdN := len(selected)/10, len(selected)/10
	files := map[string]any{}
	splitGroups := map[string]string{}
	allTexts := map[string]bool{}
	turnDist := map[int]int{}
	maxObserved := 0
	write := func(name, split string, items []record) error {
		p := filepath.Join(out, name)
		wf, e := os.OpenFile(p, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
		if e != nil {
			return e
		}
		wh := sha256.New()
		enc := json.NewEncoder(io.MultiWriter(wf, wh))
		enc.SetEscapeHTML(false)
		for _, r := range items {
			if old, ok := splitGroups[r.Group]; ok {
				return fmt.Errorf("duplicate/leaked group: %s/%s", old, split)
			}
			splitGroups[r.Group] = split
			b, _ := json.Marshal(r.Messages)
			key := digest(string(b))
			if allTexts[key] {
				return fmt.Errorf("duplicate dialogue")
			}
			allTexts[key] = true
			if e = enc.Encode(r); e != nil {
				wf.Close()
				return e
			}
			turnDist[r.Turns]++
			if r.Runes > maxObserved {
				maxObserved = r.Runes
			}
		}
		if e = wf.Close(); e != nil {
			return e
		}
		files[name] = map[string]any{"rows": len(items), "sha256": hex.EncodeToString(wh.Sum(nil)), "split": split}
		return nil
	}
	if err = write("source-holdout.jsonl", "source-holdout", selected[:holdN]); err != nil {
		return err
	}
	if err = write("dev.jsonl", "dev", selected[holdN:holdN+devN]); err != nil {
		return err
	}
	if err = write("train.jsonl", "train", selected[holdN+devN:]); err != nil {
		return err
	}
	previewN := 12
	if len(selected)-holdN-devN < previewN {
		previewN = len(selected) - holdN - devN
	}
	preview := selected[holdN+devN : holdN+devN+previewN]
	b, _ := json.MarshalIndent(preview, "", "  ")
	if err = os.WriteFile(filepath.Join(out, "review-preview.json"), append(b, '\n'), 0644); err != nil {
		return err
	}
	manifest := map[string]any{"selector_version": selectorVersion, "source": "https://huggingface.co/datasets/BelleGroup/multiturn_chat_0.8M", "revision": revision, "source_sha256": sourceHash, "raw_rows": rows, "filter_counts": counts, "qualified_unique_first_pair_groups": eligible, "selected_groups": len(selected), "content_rune_limit": maxRunes, "observed_max_content_runes": maxObserved, "turn_distribution": turnDist, "files": files, "selection_seed": "select-20261128", "group_rule": "SHA256 of whitespace-normalized first user/assistant pair; retain longest qualifying prefix per group; hash-order selection; 10% source-holdout, 10% dev, 80% train", "limitations": []string{"Automatic candidates; no semantic correctness or child-style guarantee", "Source-holdout is not independently authored gold evaluation", "Content runes are not model token counts; audit tokenizer and full prompt before training", "Grouping catches shared first pairs, not all paraphrases or near duplicates", "No runtime filters or answer routing added"}, "license_metadata": "GPL-3.0; upstream README additionally limits use to research, not commercial"}
	b, _ = json.MarshalIndent(manifest, "", "  ")
	if err = os.WriteFile(filepath.Join(out, "manifest.json"), append(b, '\n'), 0644); err != nil {
		return err
	}
	fmt.Println(string(b))
	return nil
}
