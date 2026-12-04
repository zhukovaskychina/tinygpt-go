# 2026-12-03 数学与推理唯一库存扩展

> 后续证据分级更正：本记录下方原捷径汇总及冻结validation的`rule_evidence_ready=true`不足以认证整个库存。独立shape×事实数复查确认全部两事实子类存在>50%捷径，已排除出规则泛化证据，保留为基础练习；3/4事实仅为所列启发式过门的候选子格。以 `docs/logs/2026-12-03-rule-granular-evidence-correction.md` 及绑定SHA的外置granular-shortcut-audit为当前证据口径。冻结数据与历史报告未改。

- 日期：2026-12-03（Asia/Shanghai）。
- 问题：此前窄规则课程不能仅靠改名字或重复曝光扩大；补充20M单权重后续可用的数学与推理离线库存，不能把数据正确或代码测试通过说成模型能力通过。
- 范围：仅新增 `scripts/build_rule_expansion.py`、独立 `scripts/validate_rule_expansion.py`、`scripts/test_rule_expansion.py` 和 `data/rule-expansion-v1/`；未训练、未调用GPU、未改服务/模型/旧数据、未部署、未提交。六能力原始来源及862基础事实由协调者保留。
- 根因与处理：基础算术表小，重复会把模型推向记忆；本次按归一化算术事实分集、拒绝重复事实，并增加多位运算、边界、分数小数、余数、应用题和明确要求的短过程。推理按同一图的三态查询成组，2–4事实、多种拓扑、正反说法、事实顺序、查询位置和不相交名字池变化。

## 接口与数量

最终候选库存为 `data/rule-expansion-v1/inventory-v2/` 的六个 JSONL：`math` 与 `reasoning` 各 `train/opened-dev/sealed`。只应按该目录的 manifest 选入；父目录里的夹具、审计兼容导出和中止残留不入训练。默认构建数学600,000行、推理600,000行，两个能力各6,000 opened-dev和6,000 sealed。

每条均为 `id/capability/subject/category/scene_id/split/answer/messages/metadata`；数学短过程仍为 `capability=math, format=trace`。消息无手工任务标签、无换行，user/assistant交替。输出目录存在即拒绝覆盖。所有求解器只在离线构建和判分脚本里。

数学18族：2–4位整数加减、1–3位乘法、整除、余数、小数加减、分数加减、整数/分数三态比较、三类二步运算，以及带多余信息的加减乘除应用题。使用 `Fraction` 精确计算，小数不经过浮点加减。每族分别计实际数值宽度、零、连续进/借位和direct/trace。源表达式首个子式、每条等式和结果均由独立AST白名单解释器检验。

数学按归一化事实哈希分集，同一算术事实的交换加法/乘法、不同格式和应用题表述不能跨split。同一事实的不同问法不称“新算术”。opened-dev的符号题使用训练未用的两个问法；应用题、比较、余数仍共享其受控问法，不能称所有dev都是新问法。sealed为新数值事实；推理另外使用不相交名字池。sealed内容经过程序质量审计，但未跑任何模型结果，不能误称内容从未检查。

## 先红后绿与定位阶段

1. 手写夹具先运行：`python -m unittest discover -s scripts -p test_rule_expansion.py`，初次因验证器不存在退出1（预期红）。随后实现独立文本解析，九项测试通过。
2. 变异测试包含：改标签、改实际数字、改应用题操作数、错误中间步骤、与原题无关但自身为真的算式、错误/遗漏证明边、事实变成不可比、metadata给出反向错误图。oracle不以metadata答案/边为准；18个数学家族的错误输出都拒绝。
3. 小夹具发现并修复：除法事实不能只按商去重；比较类/应用题模板的轮换不能直接使用总行号取余（18族周期会造成关联）；每族trace需按课程轮次而非总行号决定。
4. 首轮 `inventory-v1` 在尚未产生manifest时主动中止，留下部分数学文件，不交付、不入训；不覆盖它，使用新目录 `inventory-v2`。
5. 推理初版“两事实全序链”unknown只在链外，缺实体启发式可达2/3，未冻结。修为两事实路径50%、同父分叉25%、断开两边25%；三/四事实路径使用折向结构，保证证据内不可比与二跳已知问题并存。每个scene都含是/否/无法确定。两事实短边检索格按实际首末边精确配额；三个2事实形状合并后，缺实体与首末事实启发式上限50%，不隐瞒这只是很弱的门。

## 审计入口与口径

工作树里没有AGENTS提到的 `audit_train_eval_alignment.py` / `audit_rule_shortcuts.py`，但在 `D:/workspaces/GolandProjects/tinygpt-go/scripts/` 找到了原脚本并读源码。直接对新数据运行旧alignment会 `KeyError: question`；即使仅补question，原parser对保持原文的新无标签问法也报 `missing facts or malformed query`。不能为了让旧脚本通过而改写实际训练提示。旧shortcut硬需task并只读dev/holdout，还把`1/2`和`0.3`按数字前缀误判；故精确数值依独立oracle，兼容子集另报。

新审计逐行解析实际题目和实际输出，检查答案、每步过程、关系闭包、名字池、scene和数学事实跨集隔离、全量消息去重、SHA256。结构TV包含事实数、证据名字数、分量/分量大小、查询是否出现、正反事实数、格式、查询首次出现位置，均同时按答案类比较，不只算总分。捷径按族及事实数列常量、抄首/末数字、全量数字求和、仅第一/最后事实、缺查询实体等。直接评价完整表达式/闭包是离线正确算法，不算模型运行时路由，也不拿离线oracle分数当模型成绩。

## 证据与状态

全量命令：

```powershell
python -m unittest discover -s scripts -p test_rule_expansion.py
python -u scripts/build_rule_expansion.py --out data/rule-expansion-v1/inventory-v2 --math-train 600000 --reasoning-train 600000 --evaluation 6000
python -u scripts/validate_rule_expansion.py --root data/rule-expansion-v1/inventory-v2
```

全量构建、逐行独立验证均退出0。九项单元/变异测试退出0。正式结果如下：

| 文件 | 行数 | content字符数 | 格式 |
|---|---:|---:|---|
| math.train.jsonl | 600,000 | 31,611,811 | direct 474,990 / trace 125,010 |
| math.opened-dev.jsonl | 6,000 | 325,838 | direct 4,740 / trace 1,260 |
| math.sealed.jsonl | 6,000 | 318,170 | direct 4,740 / trace 1,260 |
| reasoning.train.jsonl | 600,000 | 39,656,753 | direct 449,988 / proof 150,012 |
| reasoning.opened-dev.jsonl | 6,000 | 408,764 | direct 4,488 / proof 1,512 |
| reasoning.sealed.jsonl | 6,000 | 399,124 | direct 4,488 / proof 1,512 |
| 总计 | 1,224,000 | 72,720,460 | 均为唯一完整messages内容 |

- 数学612,000个归一化事实零跨集重叠；总scene816,000个。推理训练200,000个scene，opened-dev和sealed各2,000个scene，每scene严格包含各1条是/否/无法确定，缺组0。三个实体池各256个，双向交集0。
- 结构对齐：按答案条件全部TV<0.05，最大0.030445；全量数据的实际分布在 `validation.json`。
- 捷径：`shortcut_issues=[]`；常量三态为1/3；各图族首/末事实不超过44.45%，size-path缺实体启发式49.9985%，两事实汇总缺实体50%。50%的弱门不证明模型已经学会规则，更不能宣传成广泛推理能力。
- 最长user+assistant content：数学103字符，推理97字符。字符计数不含persona/角色/BOS/EOS，最终真实tokenizer编码与完整2048上限由协调者在实际训练清单验。
- 每族行数、user/assistant字符数、metadata模板数、真实文本骨架数在 `family-inventory.json`；18个数学族每族约33,333行，显式短trace在适用族各约25%。metadata模板ID不代表实际骨架：如余数实际仅两个问法，不能把随机metadata里的6个ID称六个问法。
- `graph-structure-audit.json` 另外保留实体角色归一化后的有序边+查询结构；训练中path340、branch186、disconnected624、diamond48种结构签名，不把只有实体名字变化算结构变化。各答案的输入长度分布原始计数也保留。
- `validation.json` 内 `rule_evidence_ready=true` 仅表示本脚本所列数据结构与启发式门通过；`manifest.json` 的 `training_ready=false` 仍有效，实际模型规则证据未产生。

最终冻结清单为 `data/rule-expansion-v1/inventory-v2/manifest.json`，含全部6个JSONL及构建/验证/测试脚本SHA256。两份训练文件SHA256：

- math.train：`3b2e62daa0742c0bbb4401565daa9dc7a54ce7e437b9562c54063758fb255cf7`
- reasoning.train：`b382bbab27a0f9e77ac973f61f058d45bb36609aef3cc76c71b70b40ce8b004f`

旧shortcut在 `legacy-compat-v1` 上真实运行退出0：不改messages、只补task，开发9,672条、留出9,677条；非整数/非旧三类标签分别排除2,328/2,323条，避免分数小数被数字前缀误判。来源是正式规模预检 `alignment-gate-v1`，不是最终训练清单；原始stdout为 `data/rule-expansion-v1/legacy-compat-v1/audit.stdout.txt`。所有精确全量结论以最终 `inventory-v2/validation.json` 为准。

状态：本子任务的数据构建与独立校验已解决；协调者跨作者内容审查与实际训练清单/词表/曝光验收仍待整合。没有通过合并库存来宣称小学综合能力达标。

本轮没有训练，`-init/-vocab/-fast-kernel/batch/steps/final_loss` 不适用；拟训练只允许1–2epoch，实际 `steps×batch/行数` 及全科回放/曝光配方尚未冻结。模型训练拟合、新组合、生名、答案位CE、整组全对、严格停止、六能力矩阵均未运行，推理能力未验收，`training_ready=false`。
