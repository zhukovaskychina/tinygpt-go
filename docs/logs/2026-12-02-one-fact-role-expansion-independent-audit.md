# 扩量单事实角色课程的独立核验与新增配对评测

日期为 2026-12-02。原 G2k 的 384 个训练实体对中有 382 对答对大小八问，原开放熟名、生名分别为 39/120 和 40/120。本记录核实扩量语料的训练内容、名字暴露和两份开放评测输入。未开展训练。

逐行检查 196,608 道无标签问题及相应助手答案，全部符合原 V2 的 24 问结构、真实文字上的大小关系、翻转答案和严格输出格式。四类各 2,048 对，8,192 个无向实体对按 2,048 个互不复用名字的四人环组织，8,192 个实体各有两个不同伙伴。每个环由一个原 V2 训练或 A 熟名锚和三个新造完整名字构成。原 384 对无向边与扩量边交集为零。新训练覆盖全部 3,990 个可用名字字符，逐字核对源频率、分位数、用户输入、助手文字、答案和独立名字计数。

对 196,608 条用户消息和等量助手消息扫描旧已开留出、原两份开发、改线、换名、长链既有/合成名字及完整候选库，模型可见文字中保护名命中零，新训练名与保护名也没有双向嵌套。另用匿名保留名复检器得到零命中。6,144 个新造全名在原百万名册及 16 个历史训练文件的 2,256,586 条对话里逐字命中零；其中 263 个自身包含一段较短的历史百万池名字。此方向单列，不影响保护名检查。另有 759 个原 V2 训练名、1,289 个 A 熟名。

额外冻结了 128 个实际训练源实体对，每个类别 32 对，以及 256 个两端名字出现在训练源、但从未组成训练边的实体对，每类 64 对。后者从同一四人环未使用的对角线抽取，每环至多一对。两份面板的家族互斥，均由固定哈希选择，完全保留原 24 问和“来源成员”口径；某 checkpoint 的名字是否真正进过优化器应单独按其有序抽样核验。

正式产物为 `out/single-fact-role-expansion-verified-20261202-v1/transfer/single-fact-roles-expansion-delta-v1.tar.xz`（3,142,956 字节，SHA256 `8f6274963426dd084992f03a3730199095f25c3e70fee236859b0b2343c19db8`）。输入锁 `files.json` 的 SHA256 是 `c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c`。扩量训练 SHA256 是 `6d49ee031a4075820a5caf93ad191863a7ddc2492d3ba9ec6e8da35dbe18bac2`。独立审计 SHA256 是 `3fc9968b4699fe8cdb908afa6fe0c36c83702b8c098b225e3a070fcbe60ab62d`，额外评测清单 SHA256 是 `28df7975a5e3be8ddf5148f107b98efef67eb194c725f33820ef9d060b7efc7a`。实物在新目录解包后，逐项对比压缩包及旧 V2 数据、persona、原评分器哈希通过。

```powershell
python -B -X utf8 scripts/verify_role_expansion.py --pack data/reasoning-diagnostics/one-fact-role-expansion-v1 --out out/new-role-expansion-audit.json
python -B -X utf8 scripts/package_role_expansion.py package --source data/reasoning-diagnostics/one-fact-role-expansion-v1 --audit out/new-role-expansion-audit.json --out out/new-role-expansion-transfer
```

解包根目录 `D` 的 `train.jsonl` 是唯一新增训练文件。旧包解包根目录为 `BASE`。使用 `python D/package_role_expansion.py score --pack D --base BASE --lock-sha <上述SHA> --model CHECKPOINT --tools TOOLS --out FRESH --panel both` 同时运行原 V2 的三个面板和新增的两个面板。输出 `original/` 和 `expansion/` 下各有原生自由生成 raw、summary、条件 CE 与正常停止结果。选 `--panel expansion` 可独立运行扩量两组。

已在本机 CPU 用真实 G2k（SHA256 `8db37806d2632c55b6ee9597fcf2848469d7e1059e54157edae0cfd912d44fd5`）经冻结原评分器加载新增两份完整面板，再各限定一个完整实体对生成 24 个原始回答，核实输出格式、行数、权重和评分器 SHA。这 48 条是评分入口验证，不能作为 G2k 在两个完整面板上的准确率。原始检验在 `out/single-fact-role-expansion-verified-20261202-v1/G2k-native-scorer-smoke/`。数据及评测入口核验已完成；该课程对新伙伴识别的收益取决于后续同权重训练与开放评分结果。
