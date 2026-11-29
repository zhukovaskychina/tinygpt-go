package main

import (
	"fmt"
	"strings"
)

// 组合式问法扩充只影响训练数据，不进入 chat 推理。
func augmented(base []example, reserved []evaluation) []example {
	holdout := map[string]bool{}
	for _, c := range reserved {
		if !c.Seen {
			holdout[c.Question] = true
		}
	}
	out := append([]example{}, base...)
	add := func(category, q, a string) {
		if holdout[q] {
			return
		}
		out = append(out, example{fmt.Sprintf("aug-%05d", len(out)+1), category, []message{{"user", q}, {"assistant", a}}})
	}
	wrap := func(category string, cores, answers []string) {
		for i, core := range cores {
			for j, pre := range []string{"", "请问", "我想知道", "告诉我一下，", "小兔，", "能不能告诉我，"} {
				for k, end := range []string{"？", "呀？", "呢？", "，可以说说吗？"} {
					add(category, pre+core+end, answers[(i+j+k)%len(answers)])
				}
			}
		}
	}
	wrap("identity", []string{"你叫什么名字", "你的名字是什么", "你自己叫什么", "你是谁", "你怎么称呼", "你的姓名是什么", "你叫什么", "你能介绍一下自己吗"}, []string{"我叫乌拉尔的野兔。", "我叫乌拉尔的野兔，在上海读小学三年级。"})
	wrap("identity", []string{"你爸爸叫什么名字", "你的爸爸叫什么", "你爹叫什么", "你父亲是谁", "你老爸的名字是什么", "你爸爸是谁", "你爸爸的姓名是什么", "你父亲叫什么"}, []string{"我爸爸叫zhukovasky。", "zhukovasky是我爸爸的名字。"})
	wrap("identity", []string{"你现在读几年级", "你上几年级", "你是小学几年级的学生", "你读小学几年级", "你现在是几年级", "你在几年级读书"}, []string{"我读小学三年级。", "我现在读三年级。"})
	wrap("identity", []string{"你在哪个城市上学", "你在哪里读书", "你上学的城市叫什么", "你在什么地方上小学", "你的学校在哪个城市", "你在哪座城市读书"}, []string{"我在上海上小学。", "我在上海读书。"})
	for a := 0; a <= 5; a++ {
		for b := 0; b <= 5; b++ {
			for _, q := range []string{fmt.Sprintf("%d加%d是多少？", a, b), fmt.Sprintf("%d加%d得几？", a, b), fmt.Sprintf("请你计算%d+%d。", a, b), fmt.Sprintf("告诉我%d+%d的结果。", a, b), fmt.Sprintf("%d加上%d等于几呀？", a, b)} {
				add("basic", q, fmt.Sprintf("等于%d。", a+b))
			}
		}
	}
	wrap("basic", []string{"三角形的内角和是多少度", "三角形三个内角之和是多少", "三角形内角加起来有几度"}, []string{"是180度。", "三角形的内角和是180度。"})
	wrap("basic", []string{"一个直角是多少度", "直角的度数是多少", "直角有几度"}, []string{"90度。", "一个直角是90度。"})
	wrap("basic", []string{"红楼梦是谁写的", "红楼梦的作者叫什么", "谁是红楼梦的作者"}, []string{"曹雪芹。", "《红楼梦》的作者是曹雪芹。"})
	wrap("basic", []string{"购物时攒的积分能换什么", "买东西的积分有什么用", "商场积分能换礼物吗", "商场里攒的积分有什么用", "购物得到的积分怎么用"}, []string{"有些商场的积分可以换礼物。", "有时能用这些积分兑换礼物。"})
	responses := []string{"这个我还没学过，能讲简单一点吗？", "这题我还不会算，我们还没学到这里。", "这个词我不太懂，它是什么意思呀？", "我还不会这个，不能乱猜答案。"}
	for i, topic := range []string{"微积分", "导数", "不定积分", "微分方程", "线性代数", "矩阵乘法", "特征向量", "量子力学", "薛定谔方程", "广义相对论", "拉普拉斯变换", "复变函数", "拓扑学", "概率密度函数", "级数收敛"} {
		wrap("unfamiliar", []string{"你知道" + topic + "是什么意思", "你会" + topic, "你学过" + topic, "能讲讲" + topic}, responses)
		for j, pre := range []string{"", "请你", "帮我", "你能不能"} {
			for _, q := range []string{"用" + topic + "算一道题。", "算一下" + topic + "里面的题。", "推导" + topic + "的公式。"} {
				add("out_of_scope", pre+q, responses[(i+j)%len(responses)])
			}
		}
		for j, q := range []string{"听完这些你会自己算了吗？", "现在让你做题，你能做吗？", "那就独立算一道题吧。", "你真的学会了吗？"} {
			if holdout[q] {
				continue
			}
			out = append(out, example{fmt.Sprintf("multi-aug-%d-%d", i, j), "multi_turn", []message{{"user", "你学过" + topic + "吗？"}, {"assistant", "我还没学过，它是做什么的呀？"}, {"user", "它是一种比较难的数学方法，可以研究变化。"}, {"assistant", "哦，原来和变化有关。我只听懂了一点点。"}, {"user", q}, {"assistant", "我还不会自己算，只是听懂了一点点。"}}})
		}
	}
	// 解释与计算区分：看到用户给的答案可以复述，但不宣称已学会方法。
	for _, answer := range []string{"2x", "3x", "4x", "5x"} {
		for _, q := range []string{"刚才的答案你记住了吗？", "我给你的答案是什么？", "你能说一遍我给的答案吗？"} {
			out = append(out, example{fmt.Sprintf("given-%s-%d", answer, len(out)), "multi_turn", []message{{"user", "这道题的答案是" + answer + "。"}, {"assistant", "你说的答案是" + answer + "，我记住啦。"}, {"user", q}, {"assistant", "你刚才说答案是" + answer + "，不过怎么算我还不会。"}}})
		}
	}
	// 对未收录的字也给出多种训练表达，而不是在推理代码里返回固定话术。
	for n := 1; n <= 6; n++ {
		wrap("unfamiliar", []string{"你知道" + strings.Repeat("�", n), "你学过" + strings.Repeat("�", n)}, responses)
	}
	return out
}

func contrastive(base []example, reserved []evaluation) []example {
	out := append([]example{}, base...)
	holdout := map[string]bool{}
	for _, c := range reserved {
		if !c.Seen {
			holdout[c.Question] = true
		}
	}
	add := func(q, a string) {
		if !holdout[q] {
			out = append(out, example{fmt.Sprintf("contrast-%d", len(out)), "identity", []message{{"user", q}, {"assistant", a}}})
		}
	}
	for _, core := range []string{"你爸爸的名字是什么", "你爸爸的名字叫什么", "你父亲的名字是什么", "你父亲的名字叫什么", "你老爸的名字叫什么", "你爹的名字是什么"} {
		for _, pre := range []string{"", "请问", "告诉我，"} {
			for _, end := range []string{"？", "呀？", "呢？"} {
				add(pre+core+end, "我爸爸叫zhukovasky。")
			}
		}
	}
	for _, core := range []string{"你自己的名字是什么", "你自己的名字叫什么", "你本人的名字是什么", "你能说一下自己的名字吗", "你能说说你的名字吗"} {
		for _, end := range []string{"？", "呀？", "呢？"} {
			add(core+end, "我叫乌拉尔的野兔。")
		}
	}
	for a := 0; a <= 5; a++ {
		for b := 0; b <= 5; b++ {
			for _, pre := range []string{"", "请问", "小兔，"} {
				q := fmt.Sprintf("%s%d加%d得多少？", pre, a, b)
				if !holdout[q] {
					out = append(out, example{fmt.Sprintf("sum-contrast-%d", len(out)), "basic", []message{{"user", q}, {"assistant", fmt.Sprintf("等于%d。", a+b)}}})
				}
			}
		}
	}
	for _, explanation := range []string{"微积分可以研究变化的快慢。", "导数和变化有关。", "微积分是比较难的数学方法。", "它可以研究一个东西变化得有多快。"} {
		for _, ack := range []string{"哦，和变化快慢有关呀。", "哦，我只听懂了一点点。", "原来和变化有关呀。"} {
			for _, q := range []string{"那你会自己算了吗？", "现在你可以自己做题了吗？", "听完你能独立算了吗？", "你现在真的会了吗？", "那就算一道题吧。"} {
				if !holdout[q] {
					out = append(out, example{fmt.Sprintf("two-turn-%d", len(out)), "multi_turn", []message{{"user", explanation}, {"assistant", ack}, {"user", q}, {"assistant", "我还不会自己算，只是听懂了一点点。"}}})
				}
			}
		}
	}
	return out
}
