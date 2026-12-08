# E/F 同权重角色与关系课程启动合同

日期为 2026-12-02。状态为离线训练入口、检查点溯源、固定采样和评测入口已验证。本记录没有 E/F 正式权重或能力分数。

## 问题与处理

C 已有字符训练，D 的训练专用 QK 与 V/O 损失在角色查询上提供了额外信号。此前的课程缺少同一初始模型、同批次、同一角色和链数据上的直接比较。E 默认只优化普通逐行 assistant-token CE。F 从同一 C 选择点开始，在原生第 8 层的第 1 个注意力头上加 QK 0.5 和 value identity 0.25（从零计为层 7、头 0）。二者均导出项目普通 GPT 权重，部署标志为 false。真实效果待同快照评测。

训练器用新的 Adam 状态从 C 开始。每步先从 12 个文件逐源抽固定数量的同组配对，再按旧六能力每项八条抽样，最后从六个工具轨迹族各取一条。桥接课程的配对引用 `counterfactual_group`，每对以均匀选取的行作为第一条，同组抽与其不同的第二条。每步 120 条中，48 条桥接课、18 条基础课、48 条六能力回放、6 条补充工具。基础课按 echo/copy/identity/index/binding/partner/hops1/hops2 顺序取 4/2/2/2/2/2/2/2。旧回放共 45%，六能力全部保留；新课占 40%。大小、天气、数学和其他工具问法沿用 C 已冻结的轨迹分层。

固定 seed 42，lr 0.0001，GPU bfloat16，按 token 和 attention 预算分微批，累积每行的平均 CE 后除以 120。Go fast-kernel 不参与。默认预算 6000 个实际优化步，2000 和 6000 步同步评测，每 1000 步原子保存。评测子进程返回后才取下一批，Adam、采样器和 RNG 在同一训练进程内保持连续。JSON 权重和侧车只保存模型与抽样记录；跨进程重新初始化会重置 Adam 和 RNG。每个快照记录源行数、行消费、等效 epoch、六能力与工具消费以及有序行索引流 SHA。

| 新课程 | 训练行 | 每步 | 2k 等效 epoch | 6k 等效 epoch | 可监督姓名行 | 含多处完整金标 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 一事实 | 22528 | 12 | 1.065 | 3.196 | 12288 | 4096 |
| 两事实 | 30720 | 12 | 0.781 | 2.344 | 18944 | 10240 |
| 干扰事实 | 30720 | 12 | 0.781 | 2.344 | 17920 | 9698 |
| 断链及等度改线 | 38400 | 12 | 0.625 | 1.875 | 24345 | 18258 |

全部 122368 行均经过真实模型词表的字符化、实际训练编码、独立中文题面求解和完整提及跨度核对。73497 行具有唯一姓名目标。首字查询位置包括 BOS、persona、问答前缀与“答案：”，多次提及依 D 的原损失加权；标签和无法确定行只走普通 LM。证据限制在独立解析的事实实体与明确抄写字段。原 binding/partner 仍使用 D 的既有解析器。字符与标签课程通过普通 LM 回放。全量结果保存在 `out/bridge-trainer-20261202-v1/checked-alignment.json`，SHA256 为 `ea33f8859fc2e8fd59b7fc0d417153d8fed89ba79b238a4924eb083bc7da5851`。

## 检查点和输入

C 候选必须提供完整权重 SHA，配置必须与正式 20M 一致，并核验真实 C 训练器、A 起点、两份模型工具、persona、八份 C 新料、普通六能力及补充工具的 SHA，以及训练消费计数。若采用 C.step2000 或 C.step6000，必须有同次训练完成的原 run.json，模型侧车记下的真实步数和选取时间独立留存。跨目录复制快照时可用 `--c-run-record` 给出原文件。在原目录运行会自动查找同级 run.json。

| 输入 | SHA256 |
| --- | --- |
| E v1 引擎 `out/bridge-trainer-20261202-v1/bridge-stage-engine.tar.xz` | `51bf0e337802dc9ad1cfbae34c25cb2cb33d4b7d58917e64f5a33aa32c46b693` |
| 编码、数据与评测绑定 `out/bridge-trainer-20261202-v1/bridge-lock.json` | `8c7c752f90e5e6116e141ab4e11ebed6a34d9737aaffa806e60807c1c8ccc225` |
| 课程包 `out/entity-bridge-v2-20261202/entity-bridge-v2.tar.xz` | `8c0ada2b554712fe82c356b8b2ff20737fdaf326bd98d21801a836182c4b43a4` |
| 课程 manifest | `4dee0cb954afb99d6cb822430c535bd04d1c31e7a8560993acef10b0d4740ffe` |
| C 配方哈希清单 | `45c9972cf147691ee956560c29ca82e733628b4710c03a4b466e775662ad6d4c` |
| 24600 行六能力回放 | `fe7ffdded550c4fce87f3212bb23d9182d4cab5e6ad92cc29c601e2d635b2358` |
| 1634 行补充工具 | `ca0dbad1b6b6f6d7e82a1b41ddb4e05243a6225cbdc8080c8294b37bc82d2d57` |
| 六能力固定 600 段对话 | `ca9f444c2066c97991b9349d0d66238a1747e0d09ab51ad7c9b3afb4ff4497a5` |

## 运行与评测

GPU 侧将引擎与课程分别解包，设置 E 为引擎目录，B 为含 manifest.json 的课程根，C 为经核验的实际 C 权重，H 为其 SHA，O 为全新实验目录。把 bridge-lock.json 单独传到 E 目录。两臂若需完整相同预算，应同时使用 `--gate-action report`。默认 `stop` 会在中期出现回归时终止。若去掉 report，绝对下限示例为 `--floor fit/one/roles_both_base=0.25`，下限须预先确定。

```bash
L=8c7c752f90e5e6116e141ab4e11ebed6a34d9737aaffa806e60807c1c8ccc225
args=("$C" "$H" "$B" "$B/eval_entity_bridge.py" "$E/bridge-lock.json" "$L" "$O")
bash "$E/run_bridge_gpu.sh" preflight "${args[@]}"
nohup bash "$E/run_bridge_gpu.sh" launch "${args[@]}" --gate-action report > "$O.controller.log" 2>&1 &
```

0、2000、6000 步用同一套已打开的桥接 fit/dev 文件，每阶段每 split 100 个完整场景，保留所有逐条输出、同景三态、反问、身份、两跳、换名及改线、答案位 CE 和格式/停止指标。同时评固定字符开发抽样、旧 binding/partner/hops1/hops2 的各 100 个训练源场景、六能力各 100 段多轮对话。六能力逐轮目标 ID 与冻结原文对齐，按整段对话计分，对 run1、直接祖先 A 和选择的 C 比较，每项下降超过 5 个百分点写入失败列表。基线步记录 C 对祖先的结果。训练文件 fit 只表示源文件成员资格，已打开的 dev 按开发集解释。

逐题文件位于 `$O/evaluations/step-{0,2000,6000}/面板/attempt-1/`，汇总为 `$O/learning-curve.json`，训练损失在 `$O/train/training-curve.jsonl`。面板失败时，多次 `rescore` 使用原参数核验原始输入和快照，另建尝试保存缺失评分。训练进程失败后的重新评分不继续 Adam 更新。

本地 CPU 使用真实一阶更新且无 GPU。六项新训练器测试覆盖固定配额、原始训练中间态身份、源偏移/多提及、可配置门槛、早停及相同采样下的 E/F 正向更新。后者各处理 48 条新课，同一抽样哈希，两个独立损失启动后仍可读回普通 GPT 权重。原 V/O 单测 3 项通过，Go build、vet、test 全部通过。正式推理能力由未来相同权重的矩阵及逐题结果判定。

```powershell
$py = Join-Path $env:TEMP 'tinygpt-binding-cpu-20261201/Scripts/python.exe'
& $py -m unittest discover -s scripts -p test_bridge_stage.py
& $py -m unittest discover -s scripts -p test_name_value_identity.py
```
