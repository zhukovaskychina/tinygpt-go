# 同一训练问法下，替换实体名的配对验证

日期为 2026-12-02。A 终态在原训练问句上抄名 60/100，在不同问法的开放图诊断上仅 7/108。这两项同时改变了名字、题目和证据结构。本次检验保留原题，单独替换名字。使用已打开的开发数据，未使用封存题、封存名或 GPU。状态为 A 的配对验证已完成，C 的得分待交给同一个评测器核对。

## 数据和对照

取先前已冻结的 100 个 binding 训练场景，每场 6 个问题。原题文件 `out/mixed-training-fit-frozen-v1/train-binding.jsonl` 的 SHA256 为 `1a3a71daac056d02a75d64f9e20de44f3c19c04d00f087e58d0867ad2072ea61`。每场额外生成两个视图，一个用训练阶段见过的名字重新组合，另一个用此前公开开发题中的生名。每个视图共 600 道题，同一组原名在同一场的六问中总是使用同一份一一对应表。

- 替换按原文中完整实体的起止位置操作。每个名字字数不变，其余所有字、角色、事实顺序、大小方向、题目顺序和回答格式不变。独立审计程序仅从印出的中文问句推断角色与答案，并将姓名位置还原成同一组符号，核验了 1800 道题。两份新视图的 1200 个完整提示在原 48000 道绑定训练问句中均无重复。三个视图使用的完整名字两两无交集。
- 熟名视图的 400 个不同名字均是 A 在原绑定训练题中实际读过的完整实体。用 seed 42 重放 A 的 10000 次更新，各名在包含该实体的提示中实际出现 6–188 行次；四源总消耗 216046、252514、108242、143198，与 A 终态元数据完全一致。按 A 的四种结构化课程逐题解析，全部 100 个四名组合均未在同一原题出现，97 个场景的两个焦点名字也从未在同一道课程题里出现。
- 生名视图采用先前打开的多跳名字诊断与字符课 dev 中出现过的名字，排除原训练名字词表，再扫描 run1 全部 139 万行、A 四种新课程、六能力回放以及 C 四种字符课程的用户和助理消息。入选的 400 个名字，在这些文本及 persona 中均无连续字串命中。按 C-v2 的启动 SHA256 再验增强回放 24600 行和工具补充 1634 行，两源各 0 次命中。
- 81 个场景还保留了四个名字中每一字符与其他字符相等或不同的全部关系。其他 19 个场景里，原题的两个焦点名有完整前缀嵌套。两种改名视图都改为共享首字，并保留原字数，故另报 81 场结果。在这 81 场中，另有 78 场满足熟名两个焦点从未在 A 的结构化课程同题出现。

## A 终态结果

A 权重 SHA256 为 `680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4`，persona 为 `8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888`。本地 CPU 使用 PyTorch 2.15.0+cpu、7 个线程、batch 32、原标签、贪心最多 32 token，按完整输出及正常停止判分。原题 600 条与既有 GPU 逐题记录对照，输出 token、停止、格式和对错完全一致，姓名字位 CE 的最大绝对差为 0.0000279。

| 每栏单角色分母均为 100 | 原题 | 熟名新组合 | 开发生名 |
| --- | ---: | ---: | ---: |
| 直接抄名 | 60 | 13 | 6 |
| 名单第几位 | 33 | 0 | 0 |
| 指定事实的左侧 | 42 | 0 | 0 |
| 指定事实的右侧 | 37 | 0 | 0 |
| 指定事实中较大者 | 35 | 0 | 0 |
| 指定事实中较小者 | 45 | 0 | 0 |
| 逐题严格正确 | 252/600 | 13/600 | 6/600 |
| 同一场六问全部正确 | 0/100 | 0/100 | 0/100 |
| 姓名字位全词表条件 CE | 1.7943 | 8.2236 | 8.9878 |
| 严格格式 | 599/600 | 596/600 | 600/600 |
| 换行停止 | 600/600 | 600/600 | 600/600 |

同场景的抄名题同时正确，原题与熟名为 6/100，原题与生名为 4/100，熟名与生名为 1/100，三个视图同时正确为 0/100。其余五个角色每一对视图同时正确均为 0/100。仅看保留全部字符相等关系的 81 场，抄名分别为 50、13、6，三个视图同时正确为 0/81；再要求熟名焦点对也从未同现，78 场分别为 48、12、6，同时正确为 0/78。

同一批场景保留训练模板后，替换为已见熟名便使五个角色的整名答案全部失败。公开诊断问法的变化不足以解释这一现象。该实验定位了名字组合迁移失败，模型内产生该失败的具体机制仍待验证。

## 产物与复跑

用例目录为 `data/reasoning-diagnostics/matched-binding-names-open-v1/`，`cases.jsonl` SHA256 为 `d97f093f02b952d17f35ee4ceff0f73d59a2d35d276e6a263e674202666d415f`，`mappings.jsonl` SHA256 为 `2d272b5430b3a48b7dbdbeedd9d348eea94dbbe6554c414e1e1f9bfcdaf4daaa`。生成、独立判题和追加来源复检分别由 `scripts/prepare_matched_binding_names.py`、`scripts/audit_matched_binding_names.py` 和 `scripts/recheck_matched_binding_exposure.py` 执行。结构化同题共现由 `scripts/audit_matched_name_combinations.py` 复核。错误标签、错误答案、重复行三项破坏性输入均触发了判分守卫；用人为设定的对错验证同场景交集分母。

结果目录为 `out/matched-binding-names-20261202-v1/`。其中 `A/raw.jsonl` 保存 1800 道题的原始输出、停止原因和逐字 CE，SHA256 为 `56dab6dfbadd4ec12590f6f66f92bd0a0d98190bc207c60eff2371575eab9f5f`。`A/controls.json` 含上述子组，`c-v2-exposure.json` 记录新增两源的曝光筛查，`original-gpu-crosscheck.json` 记录原题 CPU 与 GPU 的逐题对照。

同一目录中 `matched-binding-names-ac.tar.xz` 共 197064 字节，SHA256 为 `103f3651a7a40dd9f3fbe5eab1040bb8f0d15da5f6f23d5973c12e857ca8d24b`。包含运行所需的冻结用例、普通模型代码、persona 及 A 原始结果。解包后在该目录执行以下命令，传入 C 的实际 checkpoint 路径。比较器按相同场景输出两模型均对、仅 A 对、仅 C 对、两者均错的计数。已用 A 自比复核全部 49 项，单侧正确的计数全部为零。

```bash
sha256sum --check --strict package.sha256
python -u eval_matched_binding_names.py score --model /path/to/C.json --persona persona.json --tools tools --pack . --out C --device cpu --cpu-threads 7 --batch-size 32 --tokens 32
python eval_matched_binding_names.py compare --first A --second C --out A-vs-C.json
python summarize_matched_binding_controls.py --mappings mappings.jsonl --cooccurrences structured-cooccurrence.json --raw C/raw.jsonl --out C/controls.json
```
