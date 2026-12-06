# 2026-12-04 语料机械排查、问题抽取与修正

日期：2026-12-04（Asia/Shanghai）。状态：本轮机械排查与候选导出已解决；全面语义质量、课程覆盖和模型六能力未解决。没有启动学生训练，没有覆盖主任务输入或发布权重。

## 问题与根因

固定种子20261204按数据池各抽一条，发现外层统一合同不能保证内层schema与内容质量：工具仍混用简式parameters和inputSchema；阅读存在gpu2-knowledge类别；分数trace只写一道总等式；旧CoT部分直接关系套用了“条件连起来”的冗余依据；自然对话重复笑声及无据宠物情绪推断；作文有拼接标题、拿筷子的动作衔接问题。常识池63.1%为字词属性，生活/社会/更广语文覆盖偏薄。

根因是旧来源与新来源只做过载体格式统一，未统一内层工具schema与教学步骤，也没有把开放文本质量信号和确定性答案判定分开。课程覆盖缺口不能通过机械改分类解决；模型学习效果的根因本轮未定位。

## 处理

新增离线代码，不进入模型运行时：

- `scripts/course_quality_rules.py`：工具schema与参数/调用ID检查、阅读分类、封闭语法算术及比较关系、分数通分、单跳依据、重复笑声、开放文本可疑信号、精确补丁与答案span绑定。
- `scripts/audit_repair_course.py`：输入SHA冻结、问题原文抽取、变更账本、按来源父组隔离、修后去重、输出manifest、运行前后代码指纹校验、拒绝覆盖目录。
- `scripts/test_course_quality_rules.py`、`scripts/test_audit_repair_course.py`：等值数值与逆向关系、损失位置、调用身份、误删防护、同父隔离、源文件漂移与覆盖拒绝。

精确补丁仅作用于已读样例：一条宠物对话、一条作文，以及legacy-0902来源父组的“找到了地上→照到了地上”。行级补丁受ID与消息SHA约束；父组补丁限制显式成员。保留用户轮次，聊天首答不提前使用后续才提供的“橘子”名字。保留原始来源及质量身份。

确定性修改、教学步骤调整、风格调整和疑似问题分别标注confidence；命中数不是内容错误率。不支持的语法保留未评分身份。20条可疑数据隔离待处理，未用关键词把它们宣布为已经确证的错误。

## 输入与产物证据

输入：`out/course-budget-fill-20261204-v1/export-expanded/manifest.json`，523,699行；逐文件SHA见选定运行report.json的source_files，检查结束后又全量复核一次。

唯一选定结果目录：`out/course-quality-repair-20261204-v1/full-pass-v4/`。

- `issues.jsonl`：源文件、行号、原始记录全文、规则与证据。
- `repairs.jsonl`：修前修后全文与答案span。
- `quarantine.jsonl`：20条（18条拼接标题、2条重复收尾），同父组不回流。
- `export/manifest.json`：523,679条，精确重复0，显式split=unassigned、training_ready=false、deployment=false。
- 候选manifest SHA256：`c4c93a7d5767a31615cc3d796a3e07b5badd0042412965d19b742d2b6e182320`。
- 规则代码SHA256：`e356fcd99a6ead8c3ee87ff9545b038d1ba8ab312de07e16d013442474eea5d1`。
- 驱动代码SHA256：`8b4f8879e7dd5575bc92098e3ad7eb5610fac7350a1c1510a33ca12635e8bfa4`。
- 精确补丁SHA256：`bad0aff23cf827534737a86e9cbc356de90931c9fb2b9aa852e5b6e301e15577`。

扫描阶段修改40,262条，其中模型文本25,462条、仅标注14,800条。扣除隔离项，最终候选包含文本修改25,461条、标注修改14,800条。875个confirmed命中主要是类别及精确补丁，不可描述为875个数学错误；没有把大小关系的等价反向说法判错。

| 规则 | 命中数 | 口径 |
|---|---:|---|
| 工具简式schema统一 | 952行 | 调用参数、用户消息、返回与ID不变 |
| 阅读分类修正 | 864行 | 部分同父错字另修，不增加覆盖 |
| 分数通分步骤展开 | 6,002行 | 答案值不变，每式重算 |
| 单跳冗余链式措辞 | 16,062行 | 教学表述调整，非16,062个错误结论 |
| 重复笑声前缀 | 7,233个助手轮次 | 涉及2,442条对话；保留首处，不误删哈哈镜 |
| 已读精确样例 | 8个消息修改+3个同父文字修改 | 不视为独立专家认证 |
| 开放文本待处理 | 20行 | suspected，不是确证错误率 |

## 验证

针对性代码测试20项通过：新规则13项、导出驱动2项、原合同5项。没有改Go或训练/推理内核，本轮没有重跑Go全套；此前原库的Go检查记录不冒充本轮新执行。

全量修后检查`postcheck.json`：523,679条角色、ID、答案span、隔离父组、无任务标签检查通过；8,970条工具的原始用户/调用/返回内容逐条保持不变；全量第二次执行规则无新修改、无新隔离。

实际读取证据：`out/course-quality-repair-20261204-v1/reader-check-v4/verification.json`，SHA256 `b479e702dfbc7c6cd19a0bc11b795a7e34ff412d13d1a7123738ff2c898ba402`。523,679条经过实际encode_dialog和实际train_comprehensive_course的--plan-only，退出0；最长输入1,771，低于2,048；基础4,159字的token ID未变，候选词表5,181字。使用D8数值零权重仅作读取fixture，无梯度更新、非20M训练。

实际内容预算见`summary.json`：有效内容45,983,537字符（字符级内容token口径，排除工具schema/返回/载体）；D384/L9/H12/context2048/含特殊符号词表5183的参考参数20,706,816，门槛41,413,632，余量4,569,905。该参考架构不是已选定的训练初始化。

源SHA复核与640个隔离名字检查见`source-and-held-check.json`：所有修改文本25,462条的可见文本命中0；未变行依据输入SHA仍一致和此前原库全量命中0，未重新打开封存题目内容。

完整原文样例：`out/course-quality-repair-20261204-v1/samples-before-after.md`，六核心能力与四辅助池各一条，明确不是学生生成效果。该目录README给出唯一候选和可复现命令。

复现：

```powershell
python -B scripts/test_course_quality_rules.py
python -B scripts/test_audit_repair_course.py
python -B scripts/test_course_row_contract.py
python -B -u scripts/audit_repair_course.py --source out/course-budget-fill-20261204-v1/export-expanded --out <新目录> --patches out/course-quality-repair-20261204-v1/inspected-patches.json
python -B -u out/unified-course-contract-20261204-v1/verify_training_reader.py --export <新目录>/export --out <另一个新目录>
```

诊断过程保留：v1在等值小数/分数的span绑定上终止；v2探索结果把逆向关系答案误当形式不一致，未选用；v3停止。补充测试后，v4保留等值数值及反向同义关系，v4才是冻结选定结果。独立复查首次曾按父组而非原行ID查工具原文，遇到同父多行后改为原行ID；修正后全量复查通过。这些过程问题不计为语料错误。

## 限制与后续

受支持检查：数学195,000条、比较闭包126,000条、符号CoT最终结论30,000条；各自另有7,672 / 578 / 38,533条不在本轮语法内，不得报语义通过。开放文本、知识事实与古诗没有全面认证；旧CoT证明正文也只做有限规则检查。工具不是实时MCP接入测试。

代码与数据读取通过；模型推理能力未评测、六能力未通过交付门。正式训练前仍需选择候选、冻结全局来源分组划分和最终词表/初始化、确认回放曝光与基线。没有因预算充足而自动启动训练或部署，也未直接改主任务配置。
