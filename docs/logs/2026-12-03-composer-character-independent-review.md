# 合并器与汉字事实课程独立审查

日期：2026-12-03。

## 问题与范围

只读审查 `scripts/compose_expanded_course.py`、其测试，以及 `scripts/build_character_knowledge.py`、对应测试、`data/character-knowledge-v1` 和固定原始字典。重点检查实际隔离/保留逻辑及拼音、笔画、部首目标是否来自 source，而非只看作者测试通过。

未改父代理源码、测试、配置或冻结数据；仅写本审查的报告/复核脚本/日志，不训练、不跑模型。

## 已解决的实质问题

审查初版composer时，用真实临时fixture复现了两项绕过，并即时交给父代理修复：

1. 规范化后的消息用于输出，但 `rule_fact_key(raw)` 对原始带任务标签消息取事实，`【解题】请计算12÷3` 能绕过与余数题的事实隔离。父代理改为函数内统一normalize，覆盖train/eval两侧。
2. 文档隔离键绑定source别名，同document_id但train/eval名字不同会漏检。父代理改为全局document_id集合。

最新源码的4项测试通过；我另外重新调用真实compose独立重放原反例，两项均为保留0行、对应拒绝1行。临时测试目录自动清理。修复后源码SHA为 `bcaa4ae86d95aaf8538a1a4d01643ae1cc97b04210c337ee33242ccdf3d583db`。

当前未发现其他已确认的大候选启动阻断。该结论仅限已审源码和预检；不是大候选最终输出已验收。

## 最终配置与mandatory预检

配置：`out/course-expansion-20261203/composition-inputs.json`，显式8个train源、16个eval源、640个禁止训练实体；无父目录递归glob，没有混入旧state修订版或controlled-eval文件。character的memory-dev不放进隔离排除列表，因为它刻意使用已训练事实的新问法。

按实际配置预建eval注册表：1322文档、73193上下文、12000个可识别规则数学事实。base-v3的320诗目和862核心事实与禁止实体、eval上下文、document_id、规则数学事实均无冲突，预检报告为0冲突。

base-v3旧数学有0行落入新 `text_math` 语法，故新数值事实guard不能证明其数值留出；manifest明确写 legacy outsidegrammar UNVERIFIED 是必要边界，不能据此作全局盲测/数值全新声明。整除/余数与正反比较的统一在实际新规则语法下已由测试和独立反例覆盖。

多参考按完整对话内容去重，同上下文不同回答保留；mandatory内容有before/after内容集合门，并核对320/862。全消息CR/LF、角色、训练split和完整persona/role/BOS/EOS长度在插入前检查，超长直接失败；词表仅尾部追加字符。大候选生成后仍须由协调者核验实际输出的mandatory内容、全局禁止姓名、文件hash、追加词表ID和最长完整编码；不能只据本次小fixture称大候选通过。

## 字典来源与目标核对

原始字典16142条，来源记录commit `fe6d6c2e8baa82187f4c96bbe042e43f96c05666`。独立对raw bytes计算Git blob SHA1为 `257b3e8061dd631c1f0f607e05e9c04fd1e219dd`，SHA256为 `8ae3453eacc5b0f3fdfba47eac8bb686cd73914d278e8b851ae6ef81082f80e7`，均与固定source-manifest匹配；本地MIT许可文件完整保存。这里证明本地blob与固定记录一致，未额外声称完成远程commit取证或所有原始事实的现代语言学认证。

原始词条与现有4159字符词表相交、限定单个基本CJK字，得到3936个候选字。两字 `攃`、`鷇` 的重复词条笔画/读音冲突，事实均未入训练，最终3934字、11052事实：3934笔画、3900部首、3218拼音。

独立从原始字段按字分组，逐个验证全部11052目标，与应保留字段的键集合也完全相等：

- 笔画只取全体重复记录一致的1–64整数；固定人工金标12字（人口木日月山水火土大小中）全部匹配。
- 部首只取一致、无空白的1–2字符字段，目标与原始radicals逐字相等。
- 拼音只取唯一字段，规范IPA的ɡ为ASCII g；有“另见”或不符合单个读音形式者隔离。消息只写“一种字典读音”，不宣称全音或普通话现代常用读法全集。
- 所有问句为固定事实问题，答案仅为上述字段；没有把解释/例句/释义复制入messages。全部train/develop记录完整交替且没有CR/LF。

常用poly人工对照：行、重、长、乐、还、得、觉、着、便、薄、地、的、都、曾等因source“另见”均不产生拼音目标；`和→hé`、`差→chà` 没有该标记，保留为一种来源读音，不能理解为唯一读音。完整common-poly配对在独立报告。715个字因“另见”保守隔离，剩余未出的读音还包括两字冲突及其他形式不明；不能把3934字统计称作3934字拼音全覆盖。

全部11052 memory-dev按原行保留相同事实、回答、document_id，只加新指令和opened-dev标记，逐条配对通过；这是记忆/新问法数据，不是生字或未见事实盲测。若后续按exact评分，另一个有效读音不应被泛化为汉字知识错误；单个来源读音是一个参考，不是完整可接受答案集。

该模块最长含固定persona完整编码68 token，字段事实正确映射不等于全部字在现代标准、学段和语境下均已专家认证。剩余源准确性与年级覆盖边界在manifest已注明。

## 证据与复现

```powershell
python -m unittest discover -s scripts -p test_compose_expanded_course.py
python -m unittest discover -s scripts -p test_build_character_knowledge.py
python out/course-expansion-20261203/verify_character_source_fields.py
```

4项composer和3项character测试通过。独立字典复核脚本不导入builder，重复扫描原始source和实际train/memory-dev，并验证最终文件hash。脚本拒绝覆盖既有复核报告，复现须另指定新的报告位置。

| 审查产物 | SHA256 |
|---|---|
| composer-character-independent-review.json | `e54be382f9cb6f81615706f66f3c5d0138ef4e367cd98666db1e857faa2aa299` |
| composer-independent-checks.json | `453d6c0631e713b2b240b21426ca407e8b5ea9d482ef42606673012a674cc358` |
| composer-mandatory-preflight.json | `9b3b445a6806e76b9dc4d4f492ea5396eaa7aa1a7979ad8f85f3c5f029ca3825` |
| character-source-fields-recheck.json | `30f15b49c7002e5f8f11482e7b9db9534edcc433f4f1bd521c235d030bd408fc` |
| verify_character_source_fields.py | `05a2f839aa0b97f848d0e6c2caf3cdedcceb86e41703896c032ac47f2576d6f6` |

## 状态

两项composer绕过已由父代理修复并独立复现确认。已审字典事实来源映射通过；当前无新的已确认composer启动阻断。大候选最终输出检查、全科曝光配方、权重/词表/context迁移及模型六能力和自然多轮验收均不在本次通过结论内。
