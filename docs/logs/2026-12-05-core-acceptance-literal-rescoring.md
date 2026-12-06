# 数学与上下文开放面板的离线重新计分

日期为 2026-12-05。

## 问题与根因

历史通用评分器在比较两个文本前会删除 ASCII 小数点。已有审查用真实面板 240 个小数加法样本构造反例，只删标准回答最后答案的小数点，旧评分仍给 240/240 严格匹配。这也会混淆不同编号。旧评测 raw 与 summary 保留作原始证据。新报告将旧内容结论标为 uncertified。

原始反例位于 `out/elementary-core-optimization-review-20261205-v1/fresh-review-v1/scorer-counterexample.json`。

## 处理

新增 `scripts/score_core_acceptance.py`，从已冻结的 fit/opened cases 回连原始生成。SHA 核验覆盖课程 manifest、面板 manifest、cases、原 raw、独立冻结校验器及依赖。评测器由实际 checkpoint 计算并写入的 SHA 必须与初始化 manifest 或候选训练完成审计一致。独立逐轮日志和 raw 中嵌套记录逐条一致，存在最终 controller index 时再检查其 summary、raw、turns、cases、model SHA。重复、遗漏、错配、金标替代生成历史会直接报错。

数学按实际用户提问分别解析 8 类算式，并以整数/Fraction 计算结果。精确字符串、最后数值、含单位结论、完整过程分别计分。逐位计算调用冻结独立数学校验器校验题中操作数、中间状态与结论。自然数学只报正确的数值和所需单位可以得内容分，明确要求过程的题还要有过程。自然语言替代证明超出现有语法时记为 unknown。上下文对实际源消息运行独立 oracle，用验证过的参考作为可证下界，保留大小写、标点和前导零。逐字复制以题目要求的原文为准；状态按轮核对。单轮内容、终轮结论、真实 EOS/newline/length_cap、每轮和整段均有记录。未完成案例的整段内容留空，完成门记为 false。

每个计量给出原始分母、已判数、真/假/未知数、质量权重与区间。数学分开统计 common_fit、common_new、seen_low_fit 的两种视图，只有 common_new 代表开放新算式；全源权重表只合并 common_new 与 seen_low_fit。同世界换名和独立世界分别报告，配对只在同一 pair 与 view 下连接两个臂。

## 证据

先写失败的回归用例再实现 scorer。运行 `python -B -m unittest discover -s scripts -p test_score_core_acceptance.py -v` 共 8 项全部通过。用真实题目和合成标准生成检查以下结果。输入均取自当前课程 `package/evaluation/`，未读取封存题目。

| 面板 | 标准生成整条通过 | 核验轮数 | cases SHA256 |
|---|---:|---:|---|
| core-math | 2052/2052 | 2052 | d4201cd18a2ad37c5db2d404eafca9cab90ba765f47f4e1284422d3cdf460608 |
| core-context-names | 1200/1200 | 1944 | 0f70b9561342b1ce10cb7c47c324a7b067bc5d63d7c4d3ea562045934c54814b |
| core-context-worlds | 1200/1200 | 2012 | c1a65d5757ba7aa38748801ee406dcbf957acccfdfbdcbfd3f4a03d6c0319e87 |

240/240 个最终小数被删点的变体现在都判数值错误、严格匹配失败、完整内容失败。整数字中插点、添加负号、未约分、错误单位、改进位、换操作数、编号加点/去前导零/改大小写、错中间轮但对终轮、未完成停止、替换历史、改模型/文件/单题 SHA 和缺行均有反例。验证产物位于 `out/elementary-core-scoring-fix-20261205-v1/fixture-evidence.json`，SHA256 为 `9b2831a3908401d8d264e97e36491bcb72e8e52563748a740f2abe5011f27a06`。首次 scorer SHA256 为 `14b92c67f939cc47fb352a935817d20bc12bafa7267ae93b061d606a04fd0afa`，课程 manifest 为 `54c14b44e979f0d8d46e8c0c778c4f1c17be7e4499e0a3ac0c4e440fc7b020a2`。

在工作树根目录复现，输出目录须新建。运行时也可以用 `--panel core-math` 等先处理已完成的单面板。

```powershell
python -B scripts/test_score_core_acceptance.py --evidence out/core-acceptance-fixture-reproduction
$course = 'out/elementary-core-optimization-20261205-v1'
python -B scripts/score_core_acceptance.py --course $course --role init --out out/core-offline-init
python -B scripts/score_core_acceptance.py --course $course --role candidate --out out/core-offline-candidate
```

## 状态

已修正新增开放面板的离线计分，并通过上述合成输出回归。学生实际能力由主任务收到完整原始生成后用同一版本分别计分。超出可证语法的自然输出可根据逐行分数与原始生成复核；只比较严格字串无法给出完整的语义正确率。本次只执行 CPU 侧评分测试，student_updates=0，deployment=false。

## 第二阶段：等价步骤、最简结果和状态措辞

独立复核 `fresh-review-v1/counterexamples-and-replay.json` 发现三个具体边界。第一版把顺序敏感的校验错误转成了数学错误，把合法地点措辞「你在教室里。」判为错误，又把与要求值相等的未约分分数列为正确结论。修复前保存了 `source-snapshot-v1/` 的原始代码和测试字节；以下未写全的产物路径均相对于 `out/elementary-core-scoring-fix-20261205-v1/`。

第二版在方程验算和通分后的分子求和两种步骤内允许两个加数换序。展示的等式本身必须算对，经过交换后整段仍须通过原题全部步骤与操作数的验证。无法确认的其他写法保留待复核。分数分别输出数值、是否最简、最终结论；题目要求最简时，未约分结论记错。状态题只有可验证的编号矛盾及此前同一栏位明确出现过的冲突值可据此判错，其他措辞记为待复核。

两项新增回归先在第一版上失败，修复后共 10 项通过。4,452 条标准回答及原有 240 个小数反例继续通过。240 个方程和 248 个分数题的可交换步骤全部获得完整证明认证；将交换后的和再加 1，488 个变体全部被拒。126 个自然分数题对「只答未约分数」及「保留过程但终值未约分」均通过数值等价并被拒为正确结论；4 个「教室里」返还 unknown。以上各项均为真实题目的合成生成变体。复现与证据见 `fixture-v2/fixture-evidence.json` 和 `source-snapshot-v2/files.json`。scorer SHA256 为 `e13ca61c87fcccb6eaf171937f42745ccd82feb8b276076e2ac061083a1f6a05`。

真实初始化 SHA256 为 `989c6c2b0a1657c8851de0b5dcf19687adb63ebe3f92275d39d4ff118da8fba4`。两次重算使用逐字节相同的三个 raw 与 turns 文件。2,052 条数学原有判定均相同，补报最简形式字段。两个上下文面板的整段内容分别有 106/1,200 和 107/1,200 从 false 改为 unknown，逐轮内容分别有 115 和 109 条改为 unknown。严格参考、停止和已认证正确数均相同。独立世界面板仍有 5 个未完整案例。旧报告保留在 `actual-init-v1/`，新报告为 `actual-init-v2/summary.json`，SHA256 为 `3fe54387d68a86b8eb97411e8096422ba633bb0a053bda779feb3dbe9a72cd78`，逐字段差异与原始 SHA 在 `actual-init-v2-diff.json`。此次重算时 controller 的最终 index 尚未生成。候选须使用相同 v2 计分器并在收尾时再核验最终 index。

同轮独立复核已完成。 `fresh-review-v2/report.json` 判定 ADDRESSED，SHA256 为 `6c7569b91757e0d2448877c86535f120c079e224d250ec51f3a9fd7db71a9f7a`。复核重放相同 4,452 条初始化输入，并确认三处边界与原有停止、历史、身份和分母回归。候选语义验收仍待实际输出。
