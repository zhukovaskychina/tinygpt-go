# 有向分叉与汇合 K-v2 的控制器、原生评分及父权重核验

日期为 2026-12-02。K-v1 中只要看两个查询实体是否有无向共有中间点，就能区分可判定与未知。K-v2 加入方向控制，在保留无向两步邻居的情况下，用分叉和汇合构成未知。主要训练指标是同场 12 问全对，同时分别报告方向控制、换边、分叉和汇合。每场含原图的六问与第二种等价表述的六问。原有名字和六项能力按同一检查点保留。

## 训练与祖先参照

训练每更新仍取两个完整结构场，24 个图行、42 个名字和其他课程复习、48 个六能力旧回放、6 个工具补充。每步的全词表首字辅助权重 0.25，三类各八行。上限 6,000 步、batch 120、lr 0.00005、fresh Adam。K-v2 训练源有 24,576 行，图小课四门合计曝光分别为 0.25、0.9765625、2.9296875、5.859375 个 epoch。评估用的 fit128 是原训练家族子集，open128 是公开的新图。旧 H 的16与496训练源、100个公开等度和120个独立改线场另外给分。

I2k 的熟/生名角色八问从 G6k 的 56/120、47/120 提高至 97/120、102/120，工具低于 run1 门槛。在两个祖先的原始同题输出中复算各自六项能力与21个名字整组。额外固定两个祖先能发现跨代累计下降超过5点的情况。G6k/I2k 的 I 扩量训练128角色分别为 42/128、125/128，未训练名字组合256角色分别为 92/256、253/256。`out/twohop-paired-K-engine-20261202-v2/ancestor-floors.json` SHA256 为 `d29b28cca5a66401fb94d4879ed253c7e9800b58de7a3979ea0fef3aed3cf01e`。120 场中恰少 6 场为下降 5 点，少 7 场触发硬门。单测包含此边界。

## 评分入口实测

独立评分器 `scripts/eval_twohop_paired_structures_v2.py` SHA256 为 `8cbe8db69385af07cd64cd79cd2905b2d9016d17063ee0edf29ccc520f5bc8b3`。正式 CLI 对每套完整 128 场、1,536 行使用原生不约束贪心生成。每个方向或换边各64场，分叉与汇合各32场。输出保留实际 token、文本、正常停止和三候选条件 CE，同时报告全词表首答案位 CE、整答案字符 CE 及换行和 EOS 老师强制 CE。方向控制与换边分别按两个原结构分层。软件单测通过，反转一个完整场内的一条严格结果，只扣相应场及其子桶。

本机 CPU 使用真实 G6k 权重 `f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72` 对正式 open 源的六种组合各取一整场，`--smoke-per-stratum 1 --batch-size 12 --tokens 32`。72 问格式与停止均规范，严格 23/72，all12 为 0/6，方向 0/4、换边 0/2、分叉 0/2、汇合 0/2。诊断集很小，`full_panel=false`，只能用作评分器端到端检验，K 控制器会拒绝其作为正式门结果。原文位于 `out/twohop-paired-K-engine-20261202-v2/G6k-native-72/`，raw SHA256 为 `365a93c76a59352977afda5aaaf795a573a0b7d9f73f241dd403cb7478d4409f`。

以 K-v2 真题构造 CPU 小权重夹具的4项测试通过。真实的源金标、两种表现、覆盖两个完整无放回周期、120 行普通 LM、辅助权重为零时末权严格一致、辅助开启时相同有序样本改变末权、时间戳和硬停止均已核对。对照证据保存在 `optimizer-cpu-tests-v2-geometry.log`。代码与采样通过不构成模型的正式推理验收。

## 冻结与准入结果

正式本机预检使用 G6k 原始权重、原 G 终态及相邻侧车，核对了全部18个训练源以及 H、G、I、混长、工具、正式图和额外祖先门。其21项名字整组均比 I2k 少超过 5 点，命名父和文件预检成功，能力准入须按新的双祖先门决定。注册成为 R 父需要通过完结 R 的原始全部门、源文件、优化器有序抽样、选定非零步骤及实际侧车核查。工程冻结时实际 R 候选是否通过仍由 R 原始门决定。Go build、test、vet 均通过。

| 冻结物 | SHA256 |
|---|---|
| `out/twohop-paired-K-engine-20261202-v2/paired-K-engine-v2.tar.xz`，26,304 字节 | `de2cf9273d3059fe9855cef2a8c7a68f1fe1db68a2b0a2a91caa404980eee617` |
| 引擎 `k-lock.json` | `6ceb1d23b4a5b9b8646bcd82c2f4df14e6227e84ee73502c5f8b0064127f271c` |
| `sampler-audit.json` | `af1e9562d7c3369e54b636df36db9826a915b94470fd84335ea28ce9d6488655` |
| `real-G6k-preflight.json` | `ea9cf659abe100839e5fe5a6565ff75d8a7c2fd0ed5a32caf091811e4de57338` |
| 正式 v2 图数据包 | `0075ee7c8327d407e060238ca663caac0827f8fd6cc294c3449bdeafcdcde040` |
| v2 训练源 | `b2ed4320c254385d057ea799ea5bc2b4548b69a3c6fbd229f5a3ae3f6f24508d` |
| v2 图文件锁 | `cb7b5213a79cea57e788b1f879b28653e156759f90407a987295682937df1a20` |
| v2 独立有向图审计 | `6c80dc22948323f39ccfdf3465f6d131358b5b513d879749541fec9d3ee69da8` |
| 混长文件锁 | `ecdf78c2cb1062163ef950c6bae3a3d99395fb6e5d5740fe2e380eb937346eab` |
| 工具补充策略锁 | `865db4212be75ef43876e36d197d286969e483ec7ea73364a38b8320efa608df` |

独立有向图审计确认所有方向控制世界保持无向边、查询实体位置和节点度数信息；不可确定题和可推导的配对题共享相同的中间邻居。公开名字以既有开放池定义，其中 11 个未出现在 K-v2 此次正式训练源；不要将整套公开题称为实际抽见名字的同名重组。旧训练题面查重及匿名封存名复检均为零。

正式 GPU 入口在解包引擎下，`$WEIGHT` 为已选定的 R checkpoint，`$SHA` 为其实物 SHA，`$RUN` 为对应 R 原训练目录。下例只读预检。确认其资格并决定启训后，控制器的 `train` 动作使用同一份参数，训练日志为新输出目录的 `training.log`。

```bash
python -u run_k_paired_gate.py preflight --parent-kind R \
  --parent "$WEIGHT" --parent-sha "$SHA" --parent-run "$RUN/train/run.json" \
  --out /root/autodl-tmp/unified-paired-K-20261202-v2 \
  --lock-sha 6ceb1d23b4a5b9b8646bcd82c2f4df14e6227e84ee73502c5f8b0064127f271c
```

状态为本地 K-v2 工程、正式输入、评分与采样核验完成。本次准备没有启动 K 的 GPU 研究训练。

## GPU 分发与实物核查

按后续授权，02:30:53 将正式课程原子发布到 `/root/autodl-tmp/twohop-paired-K-course-20261202-v2`，02:30:55 将引擎发布到 `/root/autodl-tmp/twohop-paired-K-engine-20261202-v2`。上传前两个路径均未存在。每份包先在独立暂存目录核对 xz SHA、逐成员解包 SHA，发布后再次从最终路径读回课程11份、引擎9份成员。远端每个目录中的 `.verified-upload.tar.xz` 保留传输原件。复现逐文件核查可运行 `python out/twohop-paired-K-engine-20261202-v2/publish_verified.py`，已有目录从最终路径只读校验。

远端以 G6k 非训练预检返回 0。对真实 R128 `bb50a293d6cf12b6297562a42851d4e8ab9edfbbda2b61f379efee9a74022038` 全部原始门复算后拒绝父资格，返回 1，末行是 `ValueError: selected R checkpoint failed the registered retention gates`。两次均未创建训练输出目录。完整运行参数以及逐项 SHA 在本机工程目录的 `remote-course.json`、`remote-engine.json`、`remote-G-preflight.json` 和 `remote-R-preflight.json`。
