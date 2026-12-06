# 综合课程补齐与20M训练协调记录

- 日期：2026-12-03（Asia/Shanghai）。
- 问题：旧综合库存虽然达到128M内容字符，实际数学与推理约66.2%，作文仅59篇已审train，旧普通chat混入大量数学跟进；不满足用户的小学综合课程目标。
- 根因：把文件库存/分类标签当作实际内容覆盖，把生成任务数当独立作品数；缺少逐来源语义审核和有限曝光约束。
- 处理：先补作文和自然对话，逐条校对实际选入旧源，新增小学1–3步工具轨迹；正式数据门通过后才启动同一20M档学生。生产、历史冻结文件不改，不部署。

## 数据阶段

规格与执行计划见 `docs/superpowers/specs/2026-12-03-balanced-course-training-design.md` 和 `docs/superpowers/plans/2026-12-03-balanced-course-training.md`。

目标系数配额：作文20%、普通对话12%、状态10%、阅读12%、知识12%、诗6%、数学含单位12%、推理8%、工具4%、其他思维链4%。这些是每样本目标的系数份额，不是数值loss或梯度份额；实际数值另报。batch200对应40/24/20/24/24/12/24/16/8/8。最终steps依据正式池大小推导，所有被选入行1–2遍，原作品/事实多任务曝光单报。

当前证据：

- `data/legacy-reviewed-course-v1/selected-reproducible-integrity.json`：54388条选定原消息全部匹配冻结expanded来源，35289条旧数学/推理/工具再次重算通过。8047条自然语义审核仍待执行；不得称旧数据已全部校对。
- `data/poetry-balanced-course-v1/`：保留320首、1280全文任务，新增接句、缺句、序号定位等实际教学任务，共14064行；属于既有诗文记忆，不是新诗泛化。
- 作文原9000任务只有250同场景情节组合跨36格，已识别独立作品不足风险，正在新增事件计划；未成文、未审稿任务不计合格篇数。
- `out/balanced-course-training-20261203/teacher-pilot-v1/`：冻结156条pilot（作文36、40主题对话40、旧源80），实际双SHA由worker绑定。

## GPU环境与数值验证

私有实例目录 `/root/autodl-tmp/elementary-balanced-20261203-v1`；原环境与其他实验不改。teacher-env为独立venv，Qwen2.5-7B-Instruct仅用于离线造课/审稿，文件下载后逐文件SHA验证。下载日志 `teacher-download.log`，正式worker要求完整raw、EOS/length与时间戳。教师本身不进入学生运行时。

训练与迁移脚本在该目录正确的 `scripts/`、`tools/`布局下执行：

```text
cd /root/autodl-tmp/elementary-balanced-20261203-v1/scripts
PYTHONPATH=../tools:. /root/miniconda3/bin/python -m unittest test_train_comprehensive_course test_migrate_course_checkpoint -v
```

`trainer-numerical-tests-v2.log`：8项全通过，含手工独立CE/aux对照、变长microbatch参数梯度对照、旧词logits与扁平权重往返。首次远端测试因错误目录布局缺模型源文件失败，修正目录后通过；不把路径失败称为数学实现失败。真实run1迁移尚未执行。

run1源 `/root/runs/elementary-20m-runs/run1.json`，SHA256 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`（本阶段重新核验一致）。原模型D384/L9/H12/GELU；正式追加词表/context后需报告实际参数数和迁移证据。

## 状态

部分解决。数据生成、教师语义审核、独立抽查、正式配方/初始化冻结、学生训练和六能力验收仍未完成。当前学生训练未启动，不能声称作文够量或综合能力达标。`go build ./...`、`go vet ./...`、`go test ./...` 已全部通过；更新后的训练/迁移16项远端检查也全部通过（trainer-numerical-tests-v4.log）。代码检查通过与模型能力通过分开记录。另见六标签实际输入核验记录 `2026-12-03-zero-task-marker-contract.md`。


## 阶段：常驻队列后续与旧4篇独立复核

日期：2026-12-03。常驻同一教师提交0005科学47、0006写作派生32、0007真实rolling200，前两批已完成下载至out/balanced-course-training-20261203/resident-v1-completed56。输入/请求SHA与worker/meta各自保留；学生训练仍未启动。

根因/处理：Qwen作文自审漏掉人工复核发现的明确错误，不能作自动合格门。root独立全文审旧4篇有据轻修版并对照原文和实际diff，1篇内容可接受、3篇仍需句读/语法/角色修正，未加入正式训练。原始年级保持，童话不算科学知识。证据：out/balanced-course-training-20261203/legacy4-independent-review-v1/reviews.jsonl，含输入SHA、逐字证据。状态：部分解决，待新修正正文独立复核及整套课程冻结。

旧4篇v3表达修正版已由root再次阅读全文并对照原文：4篇正文内容通过，scope为原年级完整虚构童话。必须标expression-edited adaptation，不能称原文逐字正确/纯教师通过；不与旧版本重复计作品。证据out/balanced-course-training-20261203/legacy4-independent-review-v2/reviews.jsonl，待教学问题/派生与最终课程门。

新正文v6先导20张真实内容卡已root逐张全文审，19可生成，1标题/观察时段冲突需改；证据out/balanced-course-training-20261203/writing-v6-card20-independent-review-v1。它们是任务卡不是作品，不能记20篇合格。下一批先导尝试纯正文输出（非旧JSON故障静默修复），避免格式要求消耗教师生成；其后仍需实际内容门，后续题材不能全是核对/分工管理。

阶段：root已读32小修的原文与新文并验证body SHA，30内容accept、2日期/空间待修；receipt out/balanced-course-training-20261203/writing-minor32-independent-review-v1。合成相框情境改变必须标creative_adaptation，原悲伤主题本身不是事实错误。软尺高年级短描述只算片段。12派生编辑全部正文/问答/提纲/素材已读，11先通过，1将决定查证误写已查的小修也于v3核验通过；引用offset逐条匹配原文，不计新作品。原始论文/教材科学判断交叉复核撤回4463源gold确定错误结论，按教材近似语境缺失隔离，新receipt在science independent-review-v2。


## 补充：13旧修文与79新修文的独立门

root全文独立读原teacher/前编辑/13新正文/完整diff及自然query，13逐body+query SHA接受，回执out/balanced-course-training-20261203/remaining13-independent-review-v1/reviews.jsonl。不是13新作品，仍按原parent计。原54审稿41accept/13minor保留，当前修订13另列，教学目标/分区/剧情去重/曝光门不自动过。

v7全200全文审100直接候选/80轻修/20隔离；legacy_review新编辑79、166延后，essay_scale独立全文复审正在进行，原100/80/20不改。79最终query单独SHA2496a0d597b8dbbfb7c0f8fb514e6ad31073d632ffdbbbad12bebc1c9da60e20进入并审，不以标题拼装替代审题。所有增加的是可追溯候选，没有学生开训或部署。
