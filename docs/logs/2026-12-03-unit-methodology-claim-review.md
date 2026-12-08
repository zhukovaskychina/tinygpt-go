# 单位任务方法归因复核

## 日期与问题

2026-12-03，Asia/Shanghai。

用户提供一段单位课程失败总结，要求检查问题所在。本轮核查总结是否符合最新证据，尤其是细拆解低拟合、chat 无内容回归、单位规则失败的根因和最小任务止损推论。

范围：读取现有源码、数据、日志和原始输出，离线重统计，运行已有 Python 测试。没有启动训练、连接 GPU、执行模型推理或修改生产代码、测试、数据和权重；仅新增本记录。此前停止实验的状态继续有效。

## 结论与根因

**部分定位，模型问题未解决，不能交付。** 评测合同、生成长度和数据分配存在确定问题；它们不能解释掉最终数值和单位的迁移缺口。唯一机制根因仍未定位。

1. **总结用了已被纠正的细拆解数字。** 从现有 128 上限 raw.txt 重新计数：coarse 训练 exact=771/817，fine=735/817，而不是旧的 645/817。fine 的 90 条恢复证明旧下降含确定的截断测量问题。最新 fine 约 89.96% exact，仍未充分拟合；其迁移最终值仅 48/240，不能说解除截断解决了迁移，也不能继续把旧 79% 全归因于长 trace 难学。
2. **全局格式各半不等于任务合同清楚。** build_units_format_ratio.build() 新增 384 行实际为 trace 向小单位 176、direct 向大单位 176、等倍率各 16；生成器的方向排列和行奇偶耦合。问题本身没有显式输出模式要求。方向内平衡的 F 已有结果，不能当作尚未尝试的确定修复。F2-B direct=117/192 exact，但最终值=156/192，39 条差异由格式造成；其余 36 条仍未取得合法正确最终答案。
3. **迁移集不能只叫新数字测试。** numeric_calc_split.build() 在 16–25 数域用 FACTS 前 12 对训练、后 12 对留出，同时改变单位/领域/倍率与数值组合。旧数域见过相关关系，故也不能叫完全未见过的单位关系。该池已经打开并反复评测，不是封存验收。
4. **答案位权重不足是待验证机制。** train_binding_course.loss_sum_rows() 对每行有效 assistant token CE 平均，没有最终答案 auxiliary CE。更长目标中最终字段的相对静态损失份额下降；这不等于实测梯度被压制，更不证明这是泛化失败的唯一原因。没有在本轮测答案位条件 CE。
5. **chat 无回归的表述超过分类器能力。** analyze_chat_alignment.classify() 用长度、包含、拒答词、最长公共片段和字符相似度分桶，不检查事实一致性。调用现有函数即可复现：金标“我在上海读书。”、预测“我在北京读书。”返回 key_fragment_variation；金标“我现在读三年级。”、预测“我现在读四年级。”也返回同类。既有 17 条 exact 丢失中的爸爸名字/年级/城市变体支持措辞误判，但拒答变体不必严格语义等价，且这组检查只覆盖基线 exact 的丢失子集，不能替代整个 chat 面板内容验收。
6. **失败输出不等于内部机制已经定位。** 数值错包含输入数字使用、计算和最终答案一致性等可能阶段。现有输出有中间计算正确而最终答案错的实例。不能把所有 value_calculation_error 都解释为乘除不会，也不能把“缺乏稳定表示”作为已证根因。cot 有历史指标下降，充分的内容归因仍缺；回放行数相同不能排除权重变化造成的干扰。

## 原始输出重统计

下表“最终”按现有严格唯一答案字段解析器比较数值和单位；不是完整推导正确率，也不是新推理结果。

| 候选 | 训练行 | 训练 exact | 训练最终值+单位 | 迁移行 | 迁移 exact | 迁移最终值+单位 |
|---|---:|---:|---:|---:|---:|---:|
| coarse / 128 | 817 | 771 | 777 | 240 | 46 | 99 |
| fine / 128 | 817 | 735 | 744 | 240 | 24 | 48 |
| F-A / 500 | 817 | 299 | 326 | 240 | 18 | 19 |
| F-B / 500 | 817 | 253 | 333 | 240 | 19 | 19 |
| F-A / 2500 | 817 | 743 | 744 | 240 | 33 | 71 |
| F-B / 2500 | 817 | 635 | 702 | 240 | 3 | 70 |

同预算 F 没有观察到最终值迁移收益，不证明方向内格式平衡永远无效；两臂拟合程度并不相同。500→2500 的源配额比例也发生变化，不能将跨预算差异全归因于步数。

## 对用户所贴改进方案的边界

- “千米↔米、2–25、direct/trace 各半”仍须先明确输出模式，否则继续让模型猜格式。2–25 只有 24 个基数，双向最多 48 个基础数值组合；只拆随机行或换说法不能自动证明新数值规则迁移。
- 训练拟合达到 95% 可以作为拟合诊断门，不能作为已学会规则的证明。拆解变更也会改变目标长度和最终字段的相对损失份额，应报告这些伴随变化。
- 最小族失败，只能支持“这个模型在这份数据、损失、训练和解码配置下未达到目标”，不足以判定模型架构或表示能力不适合。工程止损可以基于成本作决定，但不是容量上限的科学结论。
- 不再重复已完成的方向平衡实验或自动增加曝光。窄任务反复拟合应与 AGENTS.md 的唯一数据/1–2 遍通用规则证据要求明确区分，不默默突破合同。
- 用户文中“别人能搞定”的模型规模和语料范围没有具体可比实验来源，本轮不据此判断本项目容量是否足够，也不以此为扩大模型的依据。

## 处理与验证

本轮只纠正解释边界并留档，没有实施修复。重统计命令为仓库根目录 PowerShell 的 Python stdin 脚本，核心可复现如下：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path('scripts').resolve()))
from analyze_unit_diagnostics import load_rows, load_predictions, final_answer

def score(data, raw, selector):
    rows, preds = load_rows(Path(data)), load_predictions(Path(raw), selector)
    assert len(rows) == len(preds)
    exact = sum(p.strip() == r['messages'][-1]['content'].strip()
                for r, p in zip(rows, preds))
    final = sum(final_answer(p) is not None and
                final_answer(p) == final_answer(r['messages'][-1]['content'])
                for r, p in zip(rows, preds))
    print(len(rows), exact, final)

score('out/unit-reeval128-20261203/inputs/train-fine.jsonl',
      'out/unit-reeval128-20261203/fine/raw.txt', 'train-fine.jsonl')
score('data/units-numeric-calc-split-v1/holdout.jsonl',
      'out/unit-course-probe-20261202/f2-b-probes/raw.txt', 'holdout.jsonl')
```

实际同法覆盖上表六份候选的训练/迁移，并单独统计 F2-B direct；Python 命令退出 0。

既有检查：

```powershell
python -m unittest scripts.test_analyze_chat_alignment scripts.test_analyze_unit_error_taxonomy scripts.test_analyze_unit_diagnostics scripts.test_build_units_format_ratio scripts.test_build_units_numeric_calc_split
```

本轮 10 个测试通过，退出 0；这些测试没有覆盖已展示的 chat 事实反例，也没有证明模型能力。未改训练/推理路径，未跑 Go 全套，不把上述代码测试通过等同于推理能力通过。

## 输入与证据

本轮实际重算 SHA256：

| 文件 | SHA256 |
|---|---|
| out/unit-reeval128-20261203/analysis-final.json | deffb942aa3b50f1cbce1891fbc10839968f976c1b247da411e7b1069954d49f |
| out/unit-reeval128-20261203/cases-final.jsonl | 12898b24c54e7e10114c7a195f2b50b413bfe56427c2578fa37f5653d5a20c44 |
| data/units-format-ratio-calc-v1/train.jsonl | becabae96bd4d354ff8cfd293e81ff1a507e1ce93500f5871da368c2b6aaeef9 |
| data/units-format-ratio-fine-v1/train.jsonl | 4d895b291a9d943ac3af65bee5a938bcefd16622dec0e3366c68c150538c4da0 |
| data/units-numeric-calc-split-v1/holdout.jsonl | 81f2f34326f84c2d2f83e7434589147ae8b4948bc717838bcb813de7e42405de |
| scripts/train_binding_course.py | 1d0327c5bab7383f3978be6042ba3e64fd0a850e8d38c2ad7e453ce64485eed9 |

检查点未加载或重哈希；历史身份引用已有 manifest/run.json：coarse=d33791d6403e745514d6e7a755867ecc5a8e97d893f8aa6e8300ad3eea0ec760，fine=ec4b3971d14d7c87aed7391436f7fb9afe683b60cb314ec25f775342d9675435。其余候选身份及原始输出散列见 out/unit-final-review-20261203/evidence.json，不将引用散列冒充本轮远端权重验证。

原始输出：out/unit-reeval128-20261203/{coarse,fine}/raw.txt；out/unit-course-probe-20261202/{f-a,f-b,f2-a,f2-b}-probes/raw.txt。chat 逐题：out/unit-course-probe-20261202/chat-alignment.json。历史更新以 docs/logs/2026-12-03-unit-course-final-conclusions-verified.md 为依据，再由本轮重统计核查。

## 状态与下一待验证假设

部分定位，未修复，未交付。下一待验证项应由重新授权后的单因素合同决定；显式格式指令、最终答案辅助损失各是独立候选，尚不能承诺有效。当前继续停止训练，不追加模型评测。先完成内容评测校准，避免用格式指标或字符串相似度决定新的训练方向。
