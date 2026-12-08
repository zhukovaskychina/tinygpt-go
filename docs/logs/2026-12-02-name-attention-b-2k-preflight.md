# 名字注意力 B 组前 2000 步启动包

日期为 2026-12-02。状态为本地准备与核验已完成。B 组尚未启动，本记录无 B 组模型分数。

## 问题与依据

比较名字注意力辅助损失能否改善实体绑定时，需要两组从同一初始化开始，前 2000 步的学习率、数据与抽样顺序相同。A 组原定 10000 步，比较点取其真实第 2000 步快照。核验使用 `out/reasoning-expansion/clean-goal-20261201/foundation-launch.tar.xz` 中的实际启动脚本、`course-tools-v1.tar.xz` 中的原训练器，以及归档在 `foundation-2k/out/binding-foundation-v1/candidate.step2000.json.meta.json` 的记录。

原训练器用固定学习率创建 Adam，整个训练循环均未设置学习率调度。总步数决定循环终点以及中间和终点存档的命名。A 组第 1 至 2000 步和总共运行 2000 步的 B 组，学习率均为 0.0001。A 组此时的训练损失是 0.7659100294。

| 冻结项 | SHA256 |
| --- | --- |
| A 实际启动脚本 | `56edfed2dd8447f38ffdd5d7686707ae63172e1ae6eb5c004e56108e4640d6a3` |
| A 实际训练器 | `a96eca8dc379d795cd9e5d8c3196c471a217fd531f20639ab61894d46c2683c5` |
| A 第 2000 步元数据 | `8b7320566f80b83a1146ddc3adf218a84aef21f0f9695891d31c2c8aa7eeaf93` |
| A 第 2000 步权重 | `49dd6a9a5b5d15300f05e49e52f48f11e27e282c3770f70f9705511515996a33` |
| 两组共同的 run1 初始化 | `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e` |
| 两组共同的 persona | `8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888` |

## 处理与本地验证

B 组把名字注意力权重设为 0.5，选择倒数第二层（零基编号 7）的第 0 头。沿用 A 的 batch 120、seed 42、AMP、序列上限 1024、token 预算 16000、注意力预算 20000000，每 250 步记日志、每 1000 步存盘。4 项课程按 30/35/15/20 加权，旧六能力合计回放 40%。共享输入仅以只读方式加载，解释器、模型代码、训练源、回放与 persona 的哈希以及 PyTorch、NumPy 版本均记录在 `comparison.json`。B 的第 2000 步权重落在自身目录 `out/candidate.json`，A 的快照名为 `candidate.step2000.json`。两组均为 `deployment=false`。

本地以冻结的两个训练器逐一重放 2000 次更新中的 240000 行选择。每次组内顺序相符，消耗量也与 A 实际中间快照相符。全序列 SHA256 为 `d545567c4a80ac96b9e00333d8a6ad983f2aba0e59519e24a6a4e60963d80ba9`。读取原始数据的组和类别用于抽样，输入编码以两枚占位 token 替代。分别比对了语料索引、抽样、微批划分和标准 LM 损失的函数语法树。

| 数据 | 源行数 | 实抽行数 | 等效 epoch |
| --- | ---: | ---: | ---: |
| 基础名字绑定 | 48000 | 43254 | 0.901125 |
| 关系对象查找 | 336000 | 50432 | 0.150095 |
| 一跳 | 54000 | 21542 | 0.398926 |
| 二跳 | 60000 | 28772 | 0.479533 |
| 旧六能力，每项 | 4000 | 16000 | 4 |

产物均位于 `out/attention-b-2k-launch-20261202-v1/`。启动包 `attention-b-2k.tar.xz` 的 SHA256 为 `f746287662e6d2b0759e0a73bb4337d1ec4aa1a452249370f8db35ca95286ccd`。`comparison.json` 的 SHA256 为 `23dd95bce919b13b2fa9621ec8ca53bab5348d3b2dbde5e693aebd77210f9877`。完整抽样核验见 `local-sampling-check.json`。本地检查了归档往返内容、Bash 语法、启动包及所含文件的 SHA256，并预览了训练参数。

```powershell
python -X utf8 scripts/verify_name_attention_b_draws.py out/attention-b-2k-launch-20261202-v1
python -X utf8 out/attention-b-2k-launch-20261202-v1/launch_name_attention_b.py --print-command
```

## GPU 端使用

下列命令供启动时使用。它要求压缩包已置于指定路径，在 A 目录之外创建新目录。预检哈希信息、训练进度和完成时间写入 `train.log`，元数据与中间权重写入本目录的 `out/`。

```bash
archive=/root/autodl-tmp/attention-b-2k.tar.xz
b=/root/autodl-tmp/name-attention-b-2k-20261202-v1
echo "f746287662e6d2b0759e0a73bb4337d1ec4aa1a452249370f8db35ca95286ccd  $archive" | sha256sum --check --strict &&
  mkdir "$b" && tar -xJf "$archive" -C "$b" &&
  (cd "$b" && { nohup bash run_name_attention_b.sh >train.log 2>&1 </dev/null & echo $! >train.pid; })
```

启动时查看 `tail -n 10 "$b/train.log"`。训练结束后用 `bash "$b/run_name_attention_b.sh" --verify-result` 核验步数、抽样消耗、参与辅助损失的行、损失有限性和导出权重哈希。GPU 环境和训练结果留待实际运行验证。
