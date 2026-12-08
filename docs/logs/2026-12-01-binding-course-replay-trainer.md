# 两跳与名字课程的单权重回放训练器

日期：2026-12-01（上海）。

问题：旧的分组采样训练器在样本过长时，从已选 batch 尾部移除样本。这会改变每个 Adam 更新的有效行数和回放组成。新的名字/多跳课程需要在每次更新保留六项旧能力，且多个新课程可按不同权重组合。

处理：`scripts/train_binding_course.py` 复用 `tools/torch_train.py::encode_row`、原 GPT 前向与 checkpoint 导入导出。默认 batch 60：每步抽 36 行新课和 24 行回放（数学、推理、聊天、作文、工具、CoT 各 4 行）。扩到 120 时各数翻倍。新源按 `--weights` 成对抽取；每一对以均匀抽中的行为锚点，有同组其他行则均匀抽另一行，单例从单例集合抽搭档。每种新来源的期望边际行概率均匀。旧数据采样按能力均衡，各自类别内行均匀、允许跨次重复。实际每源看过的行数与按源换算的 epoch 写在 checkpoint metadata。

先抽齐整步，再按实际长度排序，以 padding 后 token 数和注意力预算切成 microbatch。每行只监督助手内容、换行与 EOS；每行 CE 对有效 token 取均值，各小批求和后统一除以整步行数，累完一次更新 Adam。允许单独运行超预算的最长单行，超模型 context 或显式 max-seq 的行提前报错并指向具体数据行。训练用普通字符 GPT checkpoint，端到端使用同一份权重。每个实验使用新的输出目录，周期 checkpoint 先写临时文件再发布，配套 metadata 和 SHA256。SIGTERM/INT 在完整更新后退出，已有步数会落盘；硬杀进程只能保留最近已写出的检查点。

证据命令：

```sh
python scripts/test_train_binding_course.py -v
python -u scripts/train_binding_course.py --init <checkpoint> --tools tools --persona <persona.json> --new <name-and-role-train.jsonl> --new <multihop-train.jsonl> --weights 1,2 --replay <six-capability-replay.jsonl> --out-dir <new-experiment-dir> --batch 60 --steps 10000 --lr 0.0001 --amp --log-every 250 --save-every 2000
```

`--new` 接受含完整 `messages` 的 JSONL，组名优先取 `counterfactual_group`、其次取 `group`；回放文件逐行有 `capability`（math/reasoning/chat/essay/tools/cot 之一），六类必须全部出现。日志由外层命令重定向到固定文件。首行给出开始时间；正常退出或中断输出终止时间。完成产物为 `candidate.json`、`candidate.json.meta.json`、`run.json`、`inputs.json`。输入、脚本和模型冻结 SHA256 由每次真实运行记录。此实现未设置题型路由或规则推理；真实能力成绩须由每次候选的六能力与推理诊断评测留档。

状态：采样测试覆盖每步六项配额、单例、变长分组、分批后样本集合守恒。此记录对应软件实现，无正式模型训练或能力交付。

2026-12-02 核对实际回放输入：`data/multihop-six-replay` 下的 replay.jsonl 共 24,000 行，六类各 4,000。以 run1-full 字表和 `data/persona/rabbit.json` 逐行检查，未登录字符、角色次序错误及超 1,024 上下文的行均为 0。最长 950 token（含 BOS、角色前缀、问答标签、换行和 EOS）。使用训练器默认长度可训练这些完整对话。远端 CPU 检查记录在 `/root/autodl-tmp/multihop-clean-20261201/logs/course-tests.log`，其中包含微批与整批梯度对照和普通 JSON 检查点回载。

本机 CPU 也通过 `test_train_binding_course.py` 两项测试（torch 2.15.0+cpu，numpy 2.5.5）。梯度测试逐参数对照，最大误差阈值 1e-6；端到端使用临时 1 层 8 维随机权重、5 行新数据与 6 行回放，batch 30 两步，检查每步精确配比、一次中间快照、时间戳、最终权重真实变化与重新加载。独立对正式 7 个课程文件逐行核对，名字课 48,000 行，1 跳 54,000 行，2–6 跳各 60,000 行，含 persona 的最长序列分别为 91、113、135、151、175、192、209，全部字符在词表内。

