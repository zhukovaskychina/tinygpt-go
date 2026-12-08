# 名字字符基础课程及固定开发评测

日期：2026-12-02（上海）。问题：两跳分类探针在名字题首字与后续字符都预测得很差。需要在同一模型上拆开观察单字复制、多字抄写、精确名字辨别和位置检索。根因尚未确定。这套课程是受控对照备选，本次未训练权重。

## 数据及隔离

来源为原训练名字池 `data/train-names.txt`（SHA256 `a06551a3d440da7fa1960f6f9398aeed7c7d98e7c8dc57fe72a53552a8c4e994`）。2–4 字操作数均完整取自该名池，包含真实与合成名字；单字仅由该池中原有字符产生。以 `out/elementary-20m/run1-full.json` 的实际词表检查全部输入与目标，检查点 SHA256 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`。源中 3,992 个不同汉字的计数范围为 569–4,896。每个汉字在单字训练中恰好 6 次成为目标：孤立回声在带标签/无标签各一次，同一字表中改变目标位置也覆盖两种提示。此等频约束适用于 echo 阶段；其他阶段各字的实际目标计数由审计报告单列。

| 文件 | 行数 | 任务 |
|---|---:|---|
| train-echo.jsonl | 23,952 | 抄单字、在两字中读指定位置 |
| train-copy.jsonl | 24,576 | 原样抄写完整 2–4 字名字 |
| train-identity.jsonl | 49,152 | 同族中 A=A、B=B 为是，A=B、B=A 为否。等长单字替换、完整前缀、完整后缀分开 |
| train-index.jsonl | 98,304 | 切换同一名字的字位，或从两个相近名字中按位置返回完整名字；名单顺序也互换 |
| dev.jsonl | 11,776 | 与课程一致的问法和输出格式，换名字族、上下文和场景 |
| fit.jsonl | 512 | 原训练中相同的孤立单字抄写题，专门观察拟合；不计入开发泛化 |

每道题同时有带任务标签和不带标签的版本，输出均为“答案：X。”。所有四个训练文件兼容已有单权重 `train_binding_course.py`，每步的旧能力回放仍为 40%。例如训练器可使用四个 `--new` 和 `--weights 1,1,1,1`，其余参数、初始化与每阶段预算按真正实验确定。数据、语料频次和 SHA256 在 `data/reasoning-diagnostics/char-identity-course-v1/manifest.json`（`f71e017af6d7e1781180e748f633fa79ed7dae8e72c55fba7b63e1c3eb10b958`）。

训练含 6,144 个多字名字族（12,288 名），开发含 384 个不相交名字族（768 名）。训练与开发没有相同题面；一个名字不能同时出现于两侧，也不能与另一侧名字等长且仅一字不同，或成为另一侧完整名字的子串。开发选单字时按源词频分四档，各 64 字。这是相对本课程的隔离；上游历史训练语料曝光需按候选另行界定。完整开发集的 4 字名字抄写仅有 24 行（12 个名字 × 两种提示），长度结果须同时看分母。

## 验证与封存

`scripts/audit_char_identity_course.py` 重新解析实际输入求金标，检查词表、哈希、分布、场景与跨集关系，验证每个原名/改名、是/否反转、位置反转与双提示对齐。报告 `out/char-identity-course-audit-20261202/audit-v2.json` SHA256 为 `ac9c64ad699e076914b3c57ce864534b81e926f2695c6bad6ae751c232e1e67a`。独立回归测试 2/2 通过，包括单字替换、前后缀、跨集内含、反事实整组及漏题拒绝。

按要求对四个训练文件执行 `scripts/seal_name_corpus.py --recheck`，返回 `files=4`、`matched_reserved_names=0`、退出码 0，保存 `out/char-identity-course-audit-20261202/reservation-recheck.json`。此次只读聚合结果，未开封验收题。复现命令如下（目标文件和目录须全新）。

```powershell
python scripts/prepare_char_identity_course.py --checkpoint out/elementary-20m/run1-full.json --out <新数据目录>
python scripts/audit_char_identity_course.py --pack <数据目录> --names data/train-names.txt --checkpoint out/elementary-20m/run1-full.json --out <新报告.json>
python scripts/test_char_identity_course.py -v
```

## A 与 run1 的同题对照

评测包 `out/char-identity-course-audit-20261202/char-identity-diagnostic-v1.tar.xz`，229,352 字节，SHA256 `0203cc5b0feae657ca6f4cd6b56738bd53864ef5c7800b1500ded13cdbfa6627`。包内包括两份开发/拟合输入、清单、完整审计、persona、两段评测代码、固定抽样和单权重运行脚本。解压到新目录后执行：

```sh
bash eval-one.sh /absolute/A-final.json /absolute/tools /absolute/new-results-for-A
bash eval-one.sh /absolute/run1.json /absolute/tools /absolute/new-results-for-run1
```

`tools` 需要与项目对齐的 `torch_gpt.py`（含 generate_batch）和 `torch_train.py`。每个模型用相同的 4,000 条开发题（280 个完整场景）及 320 条拟合题（160 个完整场景）。运行前检查固定行 ID 顺序的 SHA256 分别为 `8a9b15757ed1cd607d7389b33c6723358d90289379c0657856378a25f33d96bd` 与 `d30b99fbafc3f7cda2da4f0e7c1362b7523f17d97fed05e76f2c68514cbd8fc2`。严格贪心输出、格式/停止、逐金标字位 CE、按源字频四分位的 CE、双提示整组全对、改一字后的“是→否”成对全对、改索引后的双题全对均单列。二分类另报条件给定“答案：”后在“是/否”两个 logit 归一化的 CE 和 argmax。两侧都留原始逐题输出与模型、脚本来源指纹。

本机 CPU 用 run1 对 100 条小样本完成全链路冒烟。严格全对 0/100；其中二分类的条件 argmax 11/24，CE 0.8524。原始结果在 `out/char-identity-course-audit-20261202/run1-dev-same-template-smoke/`。这是工具验证，不是固定 4,000 行正式 A/B 结果。状态：数据和评测可用；尚无该课程训练结果或能力通过结论。

