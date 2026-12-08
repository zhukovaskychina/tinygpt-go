# 锚定两跳课程第 1000 步的 Adam 重演与评测恢复

日期为 2026-12-02。研究产物均为 `deployment=false`。

## 中断与原证据

原研究目录为 `/root/autodl-tmp/anchored-single-weight-graph-144-20261202-v1`。第 1000 步写出模型后，原名字面板的子进程报告 `torch.AcceleratorError: CUDA error: out of memory`，训练器将运行记为 failed，于 03:31:36+08:00 停止。目录包含四份模型 JSON 和侧车，另有训练行、教师和场景三条轨迹。冻结的 `train_anchored_graph.py` 第 119 行创建 Adam，第 126 行只导出配置、词表和模型参数，第 169 行在训练进程里调用评分。此时训练器仍持有学生、三个教师、梯度与 Adam 动量，也没有调用 `torch.cuda.empty_cache()`。原进程没有保存 Adam 或 RNG。失败的精确显存分配量未在报错中给出。

| 原模型步数 | 实物 JSON 的 SHA256 |
|---:|---|
| 256 | `2e70849f89f5a4c6b8ffee61313f9f73354cfeea7e4b17ff0b962c415ca30c9d` |
| 512 | `3dbd0883efe86f438b6a1dbfc58acf68814c6c0d0007fdbb3ec4bdc78f6374a4` |
| 768 | `ca54d094868cd31acf8bcbde3d685d234667f53bff24361167f752a6acd14454` |
| 1000 | `a6d40be9c65cb3f09a4e25e72005c732763d3823c07394e8164c769eaffcfdee` |

原 1000 门单独补测，03:40:30+08:00 完成，硬门失败为空。报告为 `/root/autodl-tmp/anchored-1000-gate-recovery-20261202-v1/evaluations/step-1000/report.json`，SHA256 为 `cf1d420a81ba47fe37f6b95a014007ee9670eb341af97d483575c66f427c1d59`。复杂图的开放与拟合逐题分别为 516/1536、524/1536，整场皆为 0/128。

## 恢复合同与验证

新增 `scripts/run_anchored_graph_replay.py`、`scripts/train_anchored_graph_replay_segment.py` 和 `scripts/test_anchored_graph_replay.py`。恢复以同一合格 S1024 权重（SHA256 为 `8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b`）、原三教师、11 个实际训练来源及 seed 42 起步。与原课程一致，每步 144 行、54 行普通六能力回放及 24 行训练工具，24 个图行给首答案字原生 CE 权重 0.25。重放前 1000 步用 144,000 行，其中 24,000 个图行，等效 2048 个训练场的 2000/2048 轮。使用原 PyTorch 2.12.1+cu130 的 Adam 和 BF16 学生前向。四个节点分别校完整模型文件 SHA、损失、四种哈希投影、三种物理轨迹字节、逐源逐标签数量、教师正确与实际分母以及工具抽样状态。任何差异终止并留下失败时间。

在已核对的 1000 步保存模型 state_dict、Adam state_dict、主抽样和补充聊天 RNG、图场顺序和随机袋、工具两级 RNG 和候选袋、Python 随机数状态及 PyTorch CPU/CUDA RNG。随后从 1001 开始，3000 步再保存并过原门、合格后到 6000 步。阶段恢复由完整状态 SHA、原生模型文件 SHA 和三个物理轨迹前缀 SHA 验证；检查点与状态产物不覆盖原试验。训练进入正式评测前清除无用梯度并同步/清缓存，训练子进程随后退出，释放所有活动张量和 CUDA 分配器。CPU 监督进程逐面板调原评分，至少 12,500 MiB 空闲时才开始，遇到原生 OOM 时可在独立 attempt 中重试相同参数。启动前还验证已运行的小课有带时间戳的终态且对应控制器进程已经退出。不同实验不会自动共享这一恢复入口的进程锁。

本机 CPU 用原两种图、24 个图行和真实工具补充源做两步原生 Adam 测试。原始训练器、不间断恢复训练器、首步保存再重建三条执行路径的末步模型导出逐字节相同；Adam 的 step、exp_avg、exp_avg_sq、采样和 RNG 状态也全部逐比特相同。改变一个模型哈希会在首个重演节点终止；三个物理轨迹分别被篡改都会失败；正式报告哈希错误、真实门回归、原始输出内容变动也会拒绝。两项 CPU 测试通过，Go build、vet、test 均通过。原运行未保存原始 Adam 的比特，外部能直接核对的历史真值是四份模型、全部有序训练轨迹、损失和实际曝光。

正式发布为 `out/anchored-graph-1000-exact-replay-20261202-v2/anchored-graph-exact-replay-v2.tar.xz`，SHA256 为 `6e90cea89a778393dce863c537613398e5a435188b6050eea06faf81276e6f7e`。全包锁为 `96efdfb638dc590d391528bc0312df51c8016e0e6685b19657df03a6a2584159`，历史轨迹及 36 份逐面板收据注册为 `370912b0c703c2fda57301a0f8230c979c079833441918a50c8659fe9f36e833`。早期预检的 v1 把扩量名字面板合法的子目录相对路径误判为非法。v2 核对解析后的完整路径位于同一 attempt，使用三门实物完成了所有原始文件的复检。真实预检屏蔽全部 CUDA 设备，退出码 0，无训练输出。两条日志分别为发布目录的 `cpu-tests.log` 和 `real-cpu-preflight.json`，实际远端发布收据为 `remote-replay.json`。

```bash
CUDA_VISIBLE_DEVICES='' python -u /root/autodl-tmp/anchored-graph-exact-replay-engine-20261202-v2/run_anchored_graph_replay.py preflight --out /root/autodl-tmp/anchored-graph-exact-replay-from-s1024-20261202-v1 --release-sha 96efdfb638dc590d391528bc0312df51c8016e0e6685b19657df03a6a2584159 --registration-sha 370912b0c703c2fda57301a0f8230c979c079833441918a50c8659fe9f36e833 --gate1000-sha cf1d420a81ba47fe37f6b95a014007ee9670eb341af97d483575c66f427c1d59
```

正式续训参数以 `delivery.json` 的 `continue_after_triad` 字符串数组为准。研究训练的监督进程和分阶段训练日志分别为启动时指定的 controller log 和输出目录下的 `worker-START-END.log`。本轮完成的是 CPU 工程验证和原始资料核验；尚未在 CUDA 上重演四个历史节点，因此不能提前宣布 CUDA 轨迹完全重现。

## 部分评测和已报告失败的断点恢复

v3 是最终冻结入口，原 v2 仍保留。独立复核发现两处时序：3000/6000 门在输出部分完成面板后退出，原评分器再次创建门目录会报已存在；若报告已记录硬失败，进程在写终态前退出，原先的成功门断言会阻止补齐停止记录。另有新门的空或字段缺失的完成票据可能被视作有效。

v3 对每个面板要求完整预注册文件成员，包括扩量面板的 `expansion/` 子目录，并逐文件验 SHA。重启时先核验原门身份、训练曝光和已完成面板，将原目录完整保留在同一研究输出下的 `step-N-preserved-编号`，新尝试复用通过核验的完整面板，保留先前失败日志。若原报告已写，重启使用同一评分器重算全门、核对所有指标与硬失败项，并将第一次报告的关闭时间写入 run、最终侧车和结果；一次真实硬失败会终止该权重。

CPU 夹具构造 5/12 面板完成并带后续 OOM 日志的断点，仅重算其余七面板。夹具再构造完整硬失败报告已落盘、run/result 尚未写的中断，禁掉任何新推理后完成终止归档，保留首次报告和停止时间。三项 CPU 测试全部通过。远端真实 1000 门也独立做了全量原始重读，屏蔽显卡，并使任何内存查询和推理子进程调用立即失败。12 个面板经原生评分器重读后所有报告字段都与历史一致，重新计时字段保留原 03:40:30+08:00。留存的原报告 SHA256 为 `cf1d420a81ba47fe37f6b95a014007ee9670eb341af97d483575c66f427c1d59`。

正式恢复包为 `out/anchored-graph-1000-exact-replay-20261202-v3/anchored-graph-exact-replay-v3.tar.xz`，SHA256 为 `e0e87c7dfd99d326b0a947514f1fee8a47616338b68ac665ea247c98b4a4be44`，包内锁为 `17fb39cc5c729289305aacf293f60cdfb339b4a7e7f2d6d9553ac18194c4abd0`。对应远机目录为 `/root/autodl-tmp/anchored-graph-exact-replay-engine-20261202-v3`。完整正式命令取同目录本地 `delivery.json` 的 `continue_after_triad` 参数数组；实际只读预检分别保存在 `real-cpu-preflight.json` 与 `real-native-full-gate-raw-only.json`。原输入轨迹注册和恢复门 SHA 与上表完全相同。CUDA 精确重演需在小课完成并释放显存后再开。
