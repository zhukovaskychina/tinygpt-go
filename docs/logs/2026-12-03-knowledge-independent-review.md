# 2026-12-03 知识课程独立审查

- 日期：2026-12-03，Asia/Shanghai。
- 问题：只读审查CSQ结论筛选、实际回答、源解释、选项边界与跨集近重复，以及84条补充知识的内容和来源边界。
- 范围：`scripts/build_knowledge_course.py`、其测试、`data/knowledge-course-v1`、`scripts/build_curated_knowledge.py`、`data/curated-knowledge-v1`。未改被审源码/数据、未训练、未部署。
- 状态：**v1数据验收失败，不能直接入正式训练清单**；初版parser缺陷已由协调者修复并独立复核。修订数据、语义隔离及源官方split仍需协调者验收。

## 确认问题与状态

### P1：实际数据至少六组跨split近重复

v1的document hash是原始compact question+有序options，未去空格/标点，也没有对选项排序。精确document交集为0，但并不保证事实隔离。独立按去空白/标点的question+排序选项检出：

| train | opened-dev/sealed | 相同内容的变化 |
|---|---|---|
| csq-7494 | csq-7646，dev | “我们的生活（ ）动植物。”，只shuffle选项 |
| csq-6184 | csq-6151，sealed | 工程实施“不正确”，空格+shuffle |
| csq-6927 | csq-6880，sealed | 星座图形永恒不变，仅空括号 |
| csq-439 | csq-438，sealed | 感觉器官具有学习功能，仅中英文括号 |
| csq-5893 | csq-2224，dev | 斜面高度唯一因素，仅空括号 |
| csq-11986 | csq-11969，dev | 星座决定命运，仅中英文逗号 |

完整实际messages/选项/来源解释在 `out/knowledge-review-20261203/independent-audit.json`，字段 `normalized_question_unordered_option_crosssplit_groups`。至少是泄漏下界，不代表已穷尽语义改写。

协调者随后新增规范化question+无序options的document_key。源码方向已核对；旧v1冻结文件仍有上述泄漏，需要新目录重建后独立复核，不能用修源码宣称旧文件已修。

### P1：真实训练答案把“全部淡水”偷换成“可利用淡水”

训练 `csq-11004` / `csq-11004-explain` 问“地球上可利用的淡水资源占总水资源的比例是多少？”，给出A=2.5%。解释仅说淡水资源占2.5%，没有证明“可利用”这一条件。USGS把2.5%标为全部淡水，并说明绝大部分封存在冰或地下，不能直接等同可利用淡水。[USGS原始教育图说明](https://www.usgs.gov/media/images/distribution-water-and-above-earth)

同一train里的 `csq-5410` 又正确否定“2.5%这部分全是我们人类可以利用的”。因此只做结论-索引一致仍会放入冲突知识。本条direct与explanation应一并隔离；不能只移除解释，也不应静默重标来源。

### P1：实际解释含错误物理条件及否定前后矛盾

- sealed `csq-5104-explain` 实际assistant写“只有当产生的浮力大于自身重力时才能漂浮”。静止漂浮是浮力等于重力；大于重力描述向上合力，不是静止漂浮的必要条件。[OpenStax官方教材14.4](https://openstax.org/books/university-physics-volume-1/pages/14-4-archimedes-principle-and-buoyancy)
- sealed `csq-6151-explain` 的B选项是“房屋千万不可以选在垃圾填埋场上方”。解释先说不能建、地基不稳、有隐患，再说“因此这一说法错误”，否定逻辑前后冲突。最终C字母对，并不使整段理由正确。

原始实际messages存于 `independent-audit.json` 的 `actual_semantic_error_examples`。这些是内容确证反例，并非“也许会有错”的假设。完整解释不能仅凭最后结论一致就认证；需要逐事实审查或默认隔离未审解释。

### P1：初版判断结论提取被先前句覆盖——当前源码已修

初版builder SHA256为 `22afebb681f815cf26cfa7865c40b99a864f0f13610c1ed1cc4865ccbd879077`。`conclusion_index`先收集答案句，再把tail里“说法是正确/错误”追加，最后取list[-1]，破坏原文顺序。真实执行的最小反例：

```python
conclusion_index('这种说法是正确的。但是最终正确答案是No。', ['Yes','No'], True)
# 初版实际返回0；最终明确No却被前一句“正确”覆盖。
```

以“地球是恒星。”、label0和上述解释调用admit，初版实际放行且assistant为“正确。”。这违反来源结论一致门。此次全量扫描未发现现有6774条中有相同“最终显式判断被覆盖”现实行，故区分“checker变异漏洞”与“实际文件已坏”。

协调者已修为收集所有可识别结论，互相冲突返回`conflicting_explicit_conclusions`。独立复核该反例被拒绝，测试从4项增至6项且全绿。snapshot `independent-audit.json`记录的是修复后当前parser结果false；不能把该false误读为初版从未放行。

### P2：修订规范化器百分号边界

后续修订的canonical_text在审查时删除Unicode标点，导致 `canonical_text('50%') == canonical_text('50') == '50'`；同题`['50%','30%']`与`['50','30']`得到同document_key。这可能误合并不同数值语义，也可能在gold比较中掩盖变化。v1有17条题目/选项含百分号，但本次未发现实际50%/50碰撞合并，故此处是已复现的规范化边界问题，非声称已有17条数据错误。已把最小复现发协调者，建议保留并统一%/％，与小数点/负号/分数线一样保护数值语义。

### 来源原划分与内容质量边界

CSQ固定原文12,039题，SHA256 `83cf864c3d5c92420907f425b04002754647f9c6c1c1810028b48ed21076ded6`；固定commit `9c1f1cef296d78a218d196e7bed7706aea1233f1`、blob及仓库Apache-2.0许可证均有本地manifest。来源可追溯不等于每题科学正确。

原README提80/10/10 train/validation/test，但实际JSON字段全集没有split；独立调用固定commit的Git tree API，树中亦没有split清单。当前重新哈希不能证明上游官方test未入训，也不能把本地sealed称上游官方封存测试。若找不到原划分，须明确这一限制或在正式训练选入前解决。

此外有4条admitted source的干扰选项重复（csq-5682、3278、4446、3273）。金标选项本身未因此重复，本项不直接判其答案错；仍应计入来源质量边界。

## 84条curated知识

实际读取84条train和84条`eval.memory`，后者全部来自训练document，明确标`seen_fact_new_instruction_memory`，这是记忆/指令变化验收，不是新知识留出。只有24条有topic-level外部references，其余为作者语言/地理/信息素养例子；年级与“content_reviewed”字段不能代替课程标准或专家审定。

重点抽查以下实际卡片，未发现对应结论错误：

- 四季由地轴倾斜与公转造成、南北半球季节通常相反，与[NASA季节说明](https://spaceplace.nasa.gov/seasons/en/)一致。
- 月光是反射太阳光，月相由观测到的照亮部分变化造成，与[NASA月相说明](https://spaceplace.nasa.gov/moon-phases/en/)一致。
- 水蒸气变小水滴是凝结/液化，与[USGS凝结说明](https://www.usgs.gov/water-science-school/science/condensation-and-water-cycle)一致。

此为重点样本核对，不是84条逐条外部证实，更不是全小学知识科学正确认证。通用“液体变气体”与表面蒸发的术语边界可后续更精确，但未据此把现有水循环语境直接判错。

## 证据与执行

| 要求/风险 | 独立证据 | 结果 |
|---|---|---|
| 实际回答与记录索引/解释一致 | 13,548行逐行角色、换行、actual assistant检查 | 0字段不一致，但不证明语义正确 |
| 冻结文件哈希 | 4个JSONL与manifest逐文件比较 | 全部一致 |
| 数字选项前缀边界 | 选项1/10，明确答案100的变异 | 被拒绝，没有把100当1或10 |
| 判断结论冲突 | 最小反例初版放行/修订版拒绝 | 当前parser已修，6tests绿 |
| 事实隔离 | actual question规范化+无序options | v1至少6跨集组，失败 |
| 来源解释内容 | 实际csq-5104/6151，主源科学核查 | 失败 |
| 全部知识正确性/模型能力 | 未做完整语义审查；未跑模型 | 未验收 |

运行命令：

```powershell
python -m unittest discover -s scripts -p test_build_knowledge_course.py
python out/knowledge-review-20261203/independent_review.py
```

`independent_review.py`只写自己的review artifact，拒绝覆盖已有snapshot；完整raw例子、文件SHA、字段计数和修复后变异结果在 `out/knowledge-review-20261203/independent-audit.json`。源metadata给出答案不作为科学oracle；已用实际assistant原文和独立物理/水资源来源确认反例。修订版新数据仍须在协调者选定的新目录重新执行相应隔离与内容门。

## 后续knowledge-v4定向复核

协调者使用新目录 `data/knowledge-course-v4` 修订，未覆盖v1。对本次发现的具体风险作delta复核，结果通过：

- 六项现有测试退出0；判断结论冲突最小反例被 `conflicting_explicit_conclusions` 拒绝。
- 逐行读取实际6,752条直接监督行，train5,445/opened-dev632/opened-test675。实际assistant均为正确/错误或所记录金标的字母+选项文本，无监督解释行，实际字段不一致0。
- 6,752条源解释全置于 `explanations.unreviewed.jsonl`，全部标 `unreviewed_explanation_NOT_FOR_TRAINING`；正式选入必须只用train路径，不能glob整个来源目录。
- csq-11004在全部选入split中不存在，quarantine有该条与独立审查原因；没有仅修解释而保留错误direct答案。
- 独立规范化question与无序options，跨split组0；此前六个泄漏对各最多剩一个来源代表。
- `%`不同于裸数，`％`与`%`统一；小数点、负号、分数线保留；1/10与1/100选项不能碰撞；选项shuffle与无意义标点/空白可合组。
- 五个冻结来源文件SHA及builder SHA均与v4 manifest一致。v4 manifest SHA：`848029f77eca229a6ffb26aa7dcc8fdb1e2a2897d1f77d05d000dc260bcfa945`；builder SHA：`b6f6a4e5dcb3503e1f66dfc2c89b1614b540577d3564a46cd30115836fdec19f`。
- manifest明确上游原80/10/10划分无法恢复，当前是opened-dev/opened-test，没有以新blind命名掩盖打开历史。

完整机器证据为 `out/knowledge-review-20261203/knowledge-v4-delta.json`。本delta只解决具体已发现的问题；没有重新审定6,752个科学命题。v4的 `training_ready=false` 和来源语义局限仍有效，不是“全部科学正确”或“模型知识能力通过”的结论。
