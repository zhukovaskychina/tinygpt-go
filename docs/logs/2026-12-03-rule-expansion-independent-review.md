# 数学与逻辑扩展课程独立复算审查

日期：2026-12-03。

## 问题与范围

独立审查 `data/rule-expansion-v1/inventory-v2` 和 `scripts/build_rule_expansion.py`、`validate_rule_expansion.py`、`test_rule_expansion.py`，避免仅以作者 validator/tests 通过作为正确性证据。只读源数据/脚本，不训练、不改冻结数据、不修源码。

训练/dev 允许人工查看具体样本；sealed 仅做机器规范键、哈希、实体池与汇总计算，不向人工输出封存题干/答案，不运行模型。

## 结论

数据中的数学最终答案和逐步等式、逻辑闭包标签及证据链通过独立全量重算。**规则学习证据的捷径门未通过**：作者按大类别或总事实数聚合，掩盖 2-fact 的具体结构格超过 50% 的捷径。现有 `validation.json` 中 `rule_evidence_ready=true` 不能作为这些结构格已满足门禁的依据。

这不意味着数学/逻辑标签错了，也不等于模型已经掌握或没有掌握规则；本审查没有模型能力评测。

## 根因与发现

### 1. 捷径门聚合掩盖具体结构格（P1，已复现）

`validate_rule_expansion.py:269` 按 `capability:category` 累积，287 行仅另外报告 fact-count 维度，305–306 行据此得出 `rule_evidence_ready`。没有交叉检查 graph shape × fact count，2-fact 通过结构混合把分数压在 50%，不代表每格都不含捷径。

| 实际结构格 | 启发式 | train | opened-dev |
|---|---|---:|---:|
| size-branch / facts=2 | 首事实 | 66.6687% | 66.8663% |
| size-branch / facts=2 | 末事实 | 66.6647% | 66.4671% |
| size-disconnected / facts=2 | 首事实 | 66.6647% | 66.4671% |
| size-disconnected / facts=2 | 末事实 | 66.6687% | 66.8663% |
| size-path / facts=2 | 查询名不在事实中就 unknown，否则“是” | 66.6667% | 66.6667% |

某些 2-fact 结构的弱基线是其任务定义所致：一跳 branch/disconnected 的未匹配首事实策略能总答对 unknown；完整三节点链的 unknown 必须引入链外名。这些格可作为有明确局限的基础课程，但不能把跨格混合后的 50% 当作各格均通过“规则学习证据”门。最小处置是逐格记录并让该证据门失败，或另行设计可消除捷径的任务；本只读审查未实施修复。

### 2. 数值事实隔离仅在作者的规范任务键定义下成立（P2，边界已复现）

最终 scene_id 并非原式 hash。尽管 `arithmetic_key()` 最初计算原式 hash，builder 第250行随后用实际自然题目导出的 canonical fact 覆盖它，第255行再计算 scene_id。独立递归下降解析器对全部 612,000 数学行重建规范键，所有 scene_id 匹配，规范键跨split碰撞为0。

交换律、分数约分、小数数值归一与直接/trace/应用题在规范键下确实统一，例如 `2+3` 与 `3+2`、`25×4` 与 `4×25`、`1/2+1/4` 与 `0.50+0.25`；`100÷10` 和 `200÷20` 保持不同事实，没有因同答案10被合并。训练首行原式 `91+806` 的 hash 为 `105228cab89b6ac9ea2d73323b39a70b039ca5ca334c5ed63378796cd114c53d`，实际 scene_id 则匹配规范事实 hash `3a45009f54da37dad3bc207b007eae0b8364f7028f0bac9b02b88ff40d1c3df4`。

但余数题使用 `remainder:a:b`，整除题使用 `(a/b)`，所以同一个底层整除数值关系仍可跨任务键入不同split。穷举所有 quotient/remainder 数值对，发现3对跨格式/跨split共享，其中1对 train↔dev，2对涉及sealed（只留 opaque ID/hash，不人工读取题目）。可公开的dev反例：

- train `rule-expansion-v1:math:train:0016311` 已教 `11172÷21=532`；
- opened-dev `rule-expansion-v1:math:opened-dev:0004954` 再问11172本书每21本一包，答案商532余数0。

两个问题要求的完整输出不同，因此这是超出狭义 canonical key 的底层事实复用，不应误报为 canonical hash 碰撞。若宣称所有留出数值关系从未见过，则该更强口径不成立。

### 3. 数值/实体/问法/结构没有各自独立的留出轴（P2，已确认）

表达式普通问法及逻辑header在dev有新问法，数值事实和实体也变化，但多轴同时变化，不能把分数归因到单一维度。所有算术操作骨架和逻辑graph family均跨split复用，没有 structure-only 留出。

实际题干数字归一后：word-add/sub/mul/div 的6种问法（含direct/trace）全部跨train/dev重叠；remainder两种问法全部重叠；integer-compare两种问法全部重叠；fraction-compare dev 7种骨架全部已在train。不能用 `metadata.template_id` 的范围差异替代真实问法隔离；余数与比较的template变量没有用于渲染新问法。

### 4. 作者validator接受未求值的回显答案（P2，验证器缺口）

作者 `exact(answer)` 比较表达式的值，而不要求结果为数值字面量，因此以下两条反例均被接受：

- “请计算999+1，只给结果” → `999+1`；
- “请列出每一步算式，最后写答案” → `999+1=999+1；答案：999+1`。

当前真实数据经独立 `Fraction(result_text)` 与逐步等式校验，没有发现这类回显答案。它是未来数据/严格格式验证的缺口，不是已证明当前存在这些错误训练行。伪造 scene_id/template_id 也能通过单行validator；实际数据的 scene_id已由本审查额外全量验证。

### 5. 跨producer实体池并未自动隔离（主任务已知，独立确认）

从rule sealed实际文本机器汇总的256个实体，与state v4训练实体池有 `周明川` 这一交集。state v4 train实际有2,641行消息内容包含该名字。原始冻结源未修改；协调者已计划在总合并时按消息全文排除所有heldoutnames并重新统计唯一行和曝光。单个producer内部零重叠不能替代综合训练清单的全局隔离。

## 独立方法与证据

主重算器 `out/course-expansion-20261203/rules_independent_check.py` 不从builder/validator导入主判分算法：

- 数学用自写递归下降解析器和 Fraction，解析实际题干、识别应用题运算和无关数字，验证精确余数恒等式及 `0<=r<b`；逐步trace检查每条等式、与原题子式的联系和最终值。
- 对全部600,000 train、6,000 opened-dev及6,000 sealed机器记录进行数学重算，共612,000行。train/dev各18族每族另外记录20题样本覆盖（共720），不只检查作者metadata。
- 逻辑用独立bitset Warshall闭包，实际“大/小”反向转换、每条proof原始边及unknown双向不可达均核验；全部600,000 train和6,000 dev共202,000完整all3场景通过。
- 每split的10个实际shape×2/3/4fact格，均另取20个完整all3组（每格60题）；所有现存格均覆盖，不把不存在的diamond2/3格虚报为漏测。所有场景完整包含是/否/无法确定。
- 原作者9组test通过；另对train/dev各18族错误答案共36项、错误闭包/错误proof边/伪unknown共3项做反例，作者均拒绝。上文未求值回显与伪造元数据反例则被接受，单报其范围。
- 6个最终数据文件SHA与manifest一致，源脚本SHA写入独立报告，未改源脚本或冻结数据。

复现主命令：

```powershell
python out/course-expansion-20261203/rules_independent_check.py
python -m unittest discover -s scripts -p test_rule_expansion.py
```

主脚本拒绝覆盖现有报告，复现应使用新报告路径或在新审查目录运行。补充报告记录完整跨格式数值对枚举、真实问法骨架交集、规范键手写例、跨producer姓名实际行数；反例报告单存validator接受边界。

| 产物 | SHA256 |
|---|---|
| rules-independent-review.json | `d3dbd50a31f438d6909a5779f0de1dd71842044d82b5deda91c804a1d3501cc2` |
| rules-independent-supplement.json | `7936340ccfe212921e1fbb2f3a97d24740a1b3f7a7d33d4b716986508d63e9cb` |
| rules-validator-adversarial.json | `d253570f487f8027e4a98ec3a5041fc28cd54af9846af57a49732627de391e4c` |
| rules_independent_check.py | `c9a038c6514d842a91f656e1bd4b21834c6974786f9393cbda1569505c404b30` |

## 状态

问题定位已完成，未实施修复。数学/闭包正确性通过；狭义canonical事实隔离通过；规则证据捷径门未通过，模板/结构单轴验收不完整，底层数值复用与全局实体隔离边界须由协调者处理。没有训练、模型泛化/停止/CE或六能力保持结论。
