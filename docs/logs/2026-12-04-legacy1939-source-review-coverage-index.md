# 旧1939实际选择源与逐篇校对覆盖索引

- 日期：2026-12-04，Asia/Shanghai。
- 问题：用户要求旧1939作文逐篇校对，不能以完成200或BNU总8119库存替代；须知道每个原父实际全文来源、已读版本、已编辑版本、非作者批准与最终课程准入各到哪一步。
- 根因：原1939从训练综合源抽出，后来有多个teacher/编辑/脱敏版本。来源ID相同不等正文SHA相同；历史pilot20里4篇实际审的是姓名替换后的teacher版本，不能算原文完整SHA已经审过。
- 处理：新建只读/新输出脚本`prepare_legacy1939_local_review_index.py`，重扫原训练文件全部行、1939写作源实际行与正文，逐条和冻结选择/真实BNU年级映射验证；复用当前200及有限历史确切账本。没有新teacher jobs、GPU、学生训练、部署或生产模型改动。全部local-only，原作者/学校/source URL只留本地原primary指针，不外发。

## 精确来源

实际选择清单为`data/balanced-writing-v1/plan/legacy.sources.jsonl`，1939行，SHA `1e89ef8be0d310ba7f8204b1b9453915f1282645c82147dab95470595d3538a4`。这是原1939，不是全部8119。

全部1939原行来自`data/elementary-comprehensive-v3/train.jsonl`，336736039字节，实际全文件扫描SHA `2a7fad82501ee76dd7aee4a07c01e63b450672987b2a3d8cd5549695c589873e`。按owning `prepare_balanced_writing.legacy_jobs`规则（writing、完整user/assistant对）重新核对：恰1939写作行，每个源行、canonical row SHA、正文SHA、完整原row与冻结选择逐字一致。每100000行打印可核进度，未只信旧manifest。

年级映射`legacy-body-pilot-v1/frozen/legacy1939-grade-map.local-only.jsonl` SHA `6dde8b169458dd241711c7fe12ba07405229ccec0115cf28023ff1632bcc5e40`。主BNU SHA `23acf3d8edece4cc8016e47228e72d3fa3fedc52f5359d8526985a4f004fa51c`，逐1939匹配既有owning去空白/显式字数尾规范化后的原body，不做新改写。原BNU完整文字、作者/学校/source URL仍只本地；索引给raw row/body/title SHA和行号，不借规范化声称全raw语义已审。辅助脚本SHA另存`normalizer-source-hashes.local-only.json`。

真实grade分布：G01 617、G02 486、G03 430、G04 216、G05 189、G0 1。G0保持未知，不按长度或人物年龄凑G4/6。1939唯一body SHA为1939，**不代表1939独立情节结构**。猴出园、蚁搬骨、狮鼠、探祖父母、补习班、小公主/溺爱、林楠考试等最终仍须同题族分组与曝光统计。

## 截至快照的实际审核身份

- 原文SHA精确全文AI审：216父，即当前200加历史pilot原20中的16。不是216合格作品。
- 另4父仅审过脱敏teacher变体：legacy-1698/0465/0635/0919。收据全文SHA确与teacher_body吻合，原source→teacher姓名替换链分别1/1/1/2处可重放；仍不能当原文全文已审，身份/差异对照需继续。
- 严格原文全文审核待1723，其中包括上述4个变体已审者；在所列有限账本中连源/变体语义审证据都没有的是1719。不是全仓历史已穷尽搜索，也不是未读即盲测。
- 当前200忠实校对/隔离判断已完成：143保留或编辑候选、57隔离，其中一篇原文无必要修改零ops。编辑候选不是最终内容通过。
- 非编辑者忠实校对批准只采用已冻结root当前70索引，SHA `004a4db978c09299ea9cd004a5dfe1c51ec7b221e705c26636d869ecaf92cc30`。逐条核其选择正文SHA/源原SHA/审批文件SHA/审批row SHA，且保所有课程/query/隐私/同题/编码门false。root后续正审90的新增收据晚于本快照，不混入未冻结状态。
- 旧首10真实teacher诊断和原源审证据已入当前200的重叠历史身份，不能多算10新父。旧5重试/4衍生稿的编辑后body SHA不能直接当原文SHA审，不按相似ID升级原文状态。

索引每父分别有`exact_original_fulltext_AI_review_evidence`、`current_local_copyedit_judgment_complete`、`current_local_editor_candidate`、`non_editor_copyedit_approval`、`historic_deidentified_derivative_review_only`，不把读过、写过候选、非作者批准或最终课程适用混为一个ready。120内部既取经又首次人间的source hold更正单独绑定，忠实校字不能掩盖原内容逻辑hold。

## 产物、验证及剩余工作

新目录`data/balanced-writing-v1/legacy1939-local-review-index-v1/`，均拒绝覆盖。

| 文件 | 行数 | SHA256 |
|---|---:|---|
| all1939.index.local-only.jsonl | 1939 | f4f7c95ec4ae56bd8349f9521cc5ddb064436d4b5bb0f6e5969fb969cef9da8c |
| remaining1723.exact-original-review-pending.local-only.jsonl | 1723 | 8b7f93ab3d992e5d9f07e39042557d00b1e900097df37093af63b5bf30ab42e8 |
| no1719.source-or-variant-semantic-review-evidence.local-only.jsonl | 1719 | fb91a9a1f9518f774ffcb3d22df75082927405f4801675169a76a0cc702d4d0d |

实际执行`python -u scripts/prepare_legacy1939_local_review_index.py`，全源SHA、1939实际writing行、source row/body、BNU精确规范化、200原文、70现选择/审稿链、16原源和4姓名替换变体均断言通过。完成时间`2026-12-04T04:16:12.416343+08:00`。

1939原body六任务标签命中0、640封存名命中0；历史user指令亦0，但未把任何历史user原句拷入未来QA。19行有保守隐私pattern候选，只是待审，不是已证实真实姓名/学校/地址，也不是其余1920已无隐私。没有静默改故事姓名或把“我们学校”当精确地址。程序扫描所有源不增加语义已读数，不认证专业事实或图片（没有实际图）。

许可仍为BNU研究/教学使用并保来源归属，北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目；原mix许可描述保留，非新法律核验。输出`local_only=true/not_for_gpu_or_external_upload=true/training_ready=false/deployment=false/new_parent_count=0`。实际历史student每行曝光未重算，不把历史训练选择称封存留出。

状态：**来源及有限审核覆盖索引已完成；1939逐篇语义/忠实校对未完成**。先交叉核root120/126新局部版，随后按remaining原顺序继续20篇本地小批，不等root新批独审；每批另冻receipt/候选/隔离/精确操作与完整source指针，后续只能新版本更新覆盖索引，不能覆盖本快照。数据血缘断言不代替模型或语义通过，本次没有改模型路径，无须用Go测试给数据背书。
