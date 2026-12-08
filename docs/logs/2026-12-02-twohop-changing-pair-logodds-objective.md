# 两跳同问改答的原生 log odds 训练对照

日期 2026-12-02。实验标记为 `deployment=false`。

## 问题与证据

I2k 在已打开的 K-v2 两跳开发集有 512 对同问改答题，482 对的原生生成完全相同，0 对两边均正确。首个答案字的相对 log odds 朝正确方向移动 283/512，中位幅度为 0.0068。模型对证据改变的反应弱。造成这个现象的具体模型机制尚未定位，以上开发集未进入本次损失的索引或训练。

## 训练侧改动

普通 K 为每个样例算助手 token 平均交叉熵，再给 24 行图题的首个答案字加权 0.25 倍全词表 CE。新开关额外比较同一训练场、同一表征中，字面查询完全一致、证据改变且答案 A→B 的两行。记原证据下 `m0=z0(B)−z0(A)`，改后证据下 `m1=z1(B)−z1(A)`。附加项为 8 对的 `softplus(1−(m1−m0))` 均值，建议对照系数 0.1。正反交换两行及 A/B 得到同样的损失。原证据的梯度提高 A、压低 B，改后证据的梯度提高 B、压低 A。不同题面只改变推理时正常产生的原生 logits。比较同时保留了普通 K 对稳定改写的 LM 与图首交叉熵监督。

模块 `scripts/k_pair_logodds.py` 从冻结训练索引取得真实物理行号，独立校验来源、场、表征、世界、查询后缀及异标签。每个输入截止到第一个答案字的前一位置 `答案：`。读取正常 GPT 的全词表输出并索引两个真实 token。每个优化步留下原训练行号、两个首字 token ID、log odds 变化和加权附加损失，见 `train/scene-draws.jsonl`。这部分额外做两次各 8 行的普通 GPT 前向和反传。模型及推理调用保持原定义。

## 冻结来源和预算

图训练源 SHA256 为 `b2ed4320c254385d057ea799ea5bc2b4548b69a3c6fbd229f5a3ae3f6f24508d`，场景索引为 `1cd9df5c2d2e49bbc9e5be94e39b41496d2d3f6318f8aab1d56ac103c28ed4f7`。24,576 行、2,048 场，每场 2 种表征各有 2 对改答，合计 8,192 对；8 类结构族、方向控制与表征组合各占 1,024 对。按原顺序记录的索引与金标 SHA256 为 `7bb486a32ae8f8150ec7809028adee95c8998d756eaaf8975fb9e7bca8034d6f`。

| 原金标→改动后的金标 | 训练对数 |
|---|---:|
| 否→无法确定 | 3,086 |
| 是→无法确定 | 3,058 |
| 无法确定→是 | 1,010 |
| 无法确定→否 | 1,038 |

稳定格及 sham 在普通 K 的 24 行内按照原合同训练，额外比较只选 `base` 与 `cut`。两个实验臂共用同一父权重、18 个训练源、固定种子 42、同一有序抽样、batch 120、学习率 0.00005、图首 CE 0.25、45% 回放和同一门控。6000 步的图源曝光为 `6000×24÷24576=5.859375` epoch。用固定 `--pair-weight 0` 或省略时直接调用原始 K 训练器，`--pair-weight 0.1` 启用额外项。

## 工程复核与复现

在 `out/twohop-changing-pair-comparison-20261202-v1/` 交付 `K-changing-pair-comparison-v1.tar.xz`，32,036 字节，包 SHA256 为 `0d17a332eb1a56b431fd2e27d20da2e8f3bb68618d83df273b6207ffa9fcf2f1`，`k-lock.json` 为 `02811e4187263dc06b4a33080cf3dcaf8d590249e652b92fd7c0d3cf9f4f72c8`。原 K-with-S 锁为 `3593eff8e6e7cf8abf4e7f0daa3ae5baea942ea4b571f92c7749dda938cbac33`。所有旧训练源、图、工具、预登记抽样 SHA 与六能力/名字门直接复用。通过真实 G6k 的 CPU 只读预检，原始 checkpoint SHA 为 `f34ffaf2a80f001db8104b935c08fe231b05e59c5d1e50f2f6e9ab3d3d7dde72`。其词表中是、否、无的 ID 分别为 355、161、348。预检只验证来源；原来 G6k 对 I2k 名字的回归仍由 K 的第零步门处理。

```text
python scripts/package_k_pair_objective.py --out FRESH_RELEASE
python scripts/test_k_pair_logodds.py -v
python -u ENGINE/run_k_pair_logodds_gate.py preflight --parent-kind S --parent CHECKPOINT --parent-run ORIGINAL_RUN --parent-sha PARENT_SHA --lock-sha 02811e4187263dc06b4a33080cf3dcaf8d590249e652b92fd7c0d3cf9f4f72c8 --out FRESH_OUTPUT --pair-weight 0.1
```

CPU 小夹具做了普通 K、开关 0、开关 0.1 各两次真实 Adam 更新。三个实验使用完全一样的 240 个有序样本，序列 SHA256 为 `95e589d8acd415ae49e685e1bc673a460791cb5c7c4db75fee1e57064e21f235`。前两者导出 JSON 逐字节相同，SHA256 均为 `0bdfd76c3c75c686cba00775066b7e1183af2f0a4d56088bb827e9a9cc54fe14`，末步损失均为 7.281325340270996。启用时累计监督 16 对，导出 SHA256 为 `462977d631657618182157fdb9caf1355720cab8b754495636df7622cab0b082`，总损失 7.412677764892578。四个原生 logit 的梯度通过解析符号、数值差分、交换行及标签检验。同一因果位置从整行或截断到答案前的输入得到一致 logits。Windows 小夹具用临时目录和内存锁替代 Linux 进程锁，用记录调用替代真实开门评分；两个正式入口沿用同一个冻结的全量评分实现。

原始结果在 `cpu-tests-final.log`、`real-G6k-comparison-preflight.json`、`real-control-summary.log` 和 `delivery.json`。三项 Python 测试及 Go 的 build、vet、test 均通过。状态为训练入口和对照的实现已验证；尚无此新增目标的研究权重、六能力分数或两跳泛化结论。

## 实际 G6k 对照的逐门合同

普通 G6k 两跳对照已经由主任务启动，实际使用 `scripts/run_twohop_from_retained_g.py`，签收时从该真实 run 的 `inputs.json` 核对控制器 SHA256 为 `873033e71599b90cd9ca0f90b1d5d0f23d14ee55d0e8c29ffc3f9cc21337751a`。它允许 G6k 初始存在的 21 个 I 名字组差距贯穿中途训练，每个新回归照常硬停，终态仍要求原门全过。

专用对照包 `out/twohop-from-G-changing-pair-20261202-v1/K-G6k-changing-pair-comparison-v1.tar.xz` 为 33,312 字节，SHA256 为 `53f42b474df3a54f86bdc59b96bfc1a313b3ac9fb00f9033d8b5770b6480c506`，额外控制器锁为 `12d7a1cae8adbfb9bac9653b52c95076ecfe62984c598fb2ce289c5f81686b8e`。02:51:28 上传至 GPU 独立目录 `/root/autodl-tmp/twohop-from-G-changing-pair-engine-20261202-v1` 后复核全部 18 个文件。逐门评分函数、终态选择函数的 Python 语法树与普通 G6k 实际版本一致，另以 32 种失败集合和终态组合实际比较判定。两个系数的只读预检均与真实普通臂逐项核对父注册、18 个源、初始 21 组、六个旧能力参照、persona 与普通训练参数。本地 `actual-G-remote-comparison.json` 保存两条命令和预检结果，`remote-G-comparison.json` 保存逐文件 SHA。专用入口为 `run_g_pair_logodds.py`，使用原命令的同父凭据和独立输出目录，额外传 `--g-control-lock-sha` 与 `--pair-weight`。本次仅完成工程、远端只读预检，普通臂的实测情况另行留档。
