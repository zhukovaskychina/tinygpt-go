# v8 当前183父正文版本索引

日期：2026-12-04（Asia/Shanghai）。

## 问题、处理与边界

各批正文原稿、编辑稿和元数据随访分散，需选出当前有准确既有全文批准的一个父/一个正文版本。本次只做CPU身份编译，不重新阅读/判分38或50正文，不写新问题、不自审新内容、不修改旧冻结文件。

已核183父，四组为旧Qwen3-8B native24的15原文+9编辑=24；Qwen3.5 stopped24的23（0109隔离）；OMP first76的32原文+38最新编辑=70；OMP last76的16原文+50最新编辑=66。原200父中的17隔离单独列账，selected/excluded无重叠且并集正好200，没有把替换版本加成额外父。

38最新编辑包含旧2篇v2，以及root4随访的最新v2 wrapper。root4的v2与已全文审过v1正文逐字SHA一致，继承原4篇批准；0072选最新v4，正文与v3完全相同，继承essay两条独审中0072那一行。5个metadata-only wrapper明确标`no_new_fulltext_review=true`。50旧编辑中0072旧minor不继续继承为通过，而替换到有新版确切批准的正文。

## 索引及证据

目录：`data/balanced-writing-v1/body-batch-v8/current-body-reviewed183-index-v1/`。

- `parents.actual183.body-version-index.jsonl` SHA256 `2c01f97709cce72550d3630382357e4a8529fbdf29c3775815a57d43eb52c8d3`。
- `manifest.json` SHA256 `9bb5ee3e2a56a8919d4f2ac35107dd96b99811c0503c768e3afb8b32289bc859`。
- `artifact-index.json` SHA256 `d3b4a93977ebd0a7defb7e1e27a7aca83317c5f6b7df1c13d631b12136c2ae3b`。
- `excluded.actual17.jsonl`逐父保留原隔离收据的文件SHA、行与规范row SHA。

每索引行保留父、来源组、最新版本、grade/genre/scope及其依据、原段落全文/raw SHA/段落数、selected artifact文件SHA/行/规范row SHA/正文键、准确既有全文批准文件SHA/行/规范row SHA/审稿者与通过值、原job及规范SHA和生成源引用。保留来源原scope用语，不扩成新的全库taxonomy；旧native teacher job缺scope metadata时，以已批准artifact/receipt补足；stopped原接受5篇缺此字段，以原prompt明确的完整普通文种记录规范标签和具体依据，不由长度重新认证完整性。原200 job对父、grade、genre再核，已有scope字段才直接比较它。

原8B的0016、0142、0164历史单段导出除换行还去过空格。索引同时保留已批准原段落raw与历史flat各自正文/SHA，明确其不等于只删换行，不静默统一旧bytes。prospective只删换行的SHA仅诊断，不选定/认证学生export。原8B native选显式final，思考文本与EOS不进入正文。

## 验证与定位

执行`python scripts/index_writing_v8_current_bodies.py`成功。对选用源/收据各既有SHA、native explicit-final行SHA和job、stopped24及OMP152实际raw/jobs文件SHA与逐行、183批准body SHA、5元数据wrapper前后body SHA、所有父唯一与17排除并集逐项验证。另以独立readback逐183从磁盘按文件/行重新取selected artifact和批准行，重新算规范row SHA、取出真实正文核approved raw SHA，确认均为既有accept且`new_content_verdict=null`。脚本编译通过。

构建检查先识别历史job缺scope metadata及输入wrapper无顶层父字段，在写目录前拒绝；改为显式读取实际job父、已有scope/原prompt声明，不绕过SHA或填成新审稿。早期12篇root收据引用旧12-row wrapper的SHA；本次实际生成源使用现有冻结all24 wrapper并核raw/jobs与收据所存全文，不把未重新取得的旧wrapper声称当前重验。

## 状态

索引已完成，`new_fulltext_prose_reviews=0`、`new_query_authorships=0`、`new_parent_count=0`；`independent_qualified_work_count=null`，不能说183都是独立合格作品。全部`training_ready=false`、`deployment=false`，全局独立性、split、Go编码/停止、exposure及正式预算门未通过。本任务无GPU/模型加载/训练/部署/提交。随后按root新排期切到v11前50全文联合审。
