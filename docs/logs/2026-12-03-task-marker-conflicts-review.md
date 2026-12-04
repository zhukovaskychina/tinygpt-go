# 任务标签审计的20组多目标候选内容复核

日期：2026-12-03（Asia/Shanghai）。

## 问题与范围

根任务的全位置标签审计发现20组相同user序列、多个assistant目标候选，要求只读查看实际源行判断冲突，而非因字符串不同自动剔除。范围仅 `out/balanced-course-training-20261203/task-marker-audit-v1/question-target-review.jsonl` 的20组，不对原库全量语义正确性背书。

## 根因与结果

20组共60个不同源行，实际全部来自 `data/elementary-comprehensive-v3/train.jsonl`，category=multi_turn、两轮对话。同一窄模板族为4种微积分/导数介绍×5种追问×3种首答。

三种首答为“哦，和变化快慢有关呀。”、“原来和变化有关呀。”、“哦，我只听懂了一点点。”；每组第二assistant全部逐字相同：“我还不会自己算，只是听懂了一点点。”。这些是兼容对话回应，并非相互矛盾的数值或事实金标，也不必声称逐字同义。

审计检测键只包含user序列，未包含前轮assistant历史；第二轮完整因果prompt本来不同。因此不能用user序列相同加整段assistant序列不同，自动判定后轮金标冲突。normalization-induced=0已独立核对，六label在这60条实际消息均为零。

最终分类：20组 `compatible_dialogue_alternatives`；已确认目标冲突0；建议排除source行清单 `[]`。没有作文、字源或诗文归属候选，没有可独立重算的数值求解冲突，不需要伪造算术oracle证据。

## 处理与证据

只写新审查产物 `out/balanced-course-training-20261203/task-marker-conflicts-review.jsonl`，未改任何源数据。逐组保留来源path、1-based line、ID、原始完整row/messages/答案、物理源行SHA（含换行）、文件SHA、分类原因和空排除清单。独立重新计算audit用的规范JSON哈希，全部user序列哈希、assistant目标哈希和ID均与候选表匹配；扫描源文件同时重算全文件SHA与audit报告一致。

| 证据 | SHA256 |
|---|---|
| 源elementary-comprehensive-v3/train.jsonl | 2a7fad82501ee76dd7aee4a07c01e63b450672987b2a3d8cd5549695c589873e |
| 原report.json | 38dc5b2829b03052931f150da6ebabe74d0a0f971f5f2c9e859910de03620d7e |
| 原question-target-review.jsonl | dd54d14e0f9948c5361298b6824a07efd653c076ae9c860c28f551db7f42926c |
| 新task-marker-conflicts-review.jsonl | 6793128f118a638eb4d560a4cdbed0f8a4618ff5c1e8f34e10af0c98a9e1feb7 |

## 局限与状态

本20组多目标冲突复核已完成，未确认需排除的源行。其教学内容仍只是窄“不装懂/暂不会计算”课程，不能称多轮状态保持或真实计算通过。其中“微积分是比较难的方法”对应的变化首答补了题面未直接陈述的内容；“它可以研究...”没有显式命名先行词。这些上下文/教学质量局限已逐组记录，仍须正式课程内容门审查；没有据此虚构相互冲突金标，也没有称全原库正确。

未训练、未GPU操作、未部署、未改变任何冻结源或评测。最新训练/迁移16项远端数值测试由根任务另行运行并全通过，证据 `trainer-numerical-tests-v4.log`；该代码证据与本20组内容审查不同。
