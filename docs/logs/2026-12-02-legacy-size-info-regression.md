# 旧大小比较和信息不足任务的同题回归包

日期为 2026-12-02，时区 Asia/Shanghai。

## 问题与根因

20M 原模型在天干名大小题曾得到 97/100，换名后得到 55/100，当时换名预测 100 次都是“是”。原 `dev_size2_20m.py` 在最后一个“答案：”之后查找标签子串，没有答案栏也在整段中查找。历史分数因此允许裸标签、额外话语和未正常停止的答案。旧信息题则使用 Go 的严格 proof 格式，题面、输出字段和 token 预算都有区别。需要在同一权重和原题上同时检验任务能力、单类塌缩和格式变化。

## 输入

全部来源都是此前打开的开发或测试材料。两种历史 persona 文件的四个字段相同。原生输入统一为 BOS 加 persona、`问：`、完整原题、换行和 `答：`。size 旧程序带 `【推理】`，按训练格式使用原题，贪心 32 token，换行或 EOS 停止。mixed 信息题取 `data/mixed-7m/v1/dev.jsonl` 各 category 前 100 行，保留原生标签和直答目标，使用相同 32 token 预算。旧 info-transfer 整包无任务标签，延续原命令的 48 token、禁止生成 BOS、严格 proof，并按原顺序覆盖两个公开划分。

| 来源 | 计分行 | 不同题面 | 是 / 否 / 无法确定 |
|---|---:|---:|---|
| dev-size2-native | 100 | 96 | 55 / 45 / 0 |
| dev-size2-renamed | 100 | 96 | 55 / 45 / 0 |
| size2-new-entities | 100 | 100 | 33 / 40 / 27 |
| size2-familiar-names | 100 | 26 | 33 / 40 / 27 |
| mixed information-step1 | 100 | 91 | 29 / 30 / 41 |
| mixed information-step2 | 100 | 98 | 33 / 33 / 34 |
| public-info-dev | 200 | 200 | 64 / 68 / 68 |
| public-info-test | 400 | 400 | 128 / 136 / 136 |

两种 size 配对按照冻结行号、原 ID、事实序列、比较方向、查询和双向一对一实体映射逐题验证。原生与重命名 100 行都含 4 个重复 ID。熟名两事实包中 100 行仅有 26 种题面，因此同时输出按历史行数和去重题面计分的结果。

## 处理与复现

`scripts/freeze_legacy_size_info.py` 冻结 1,200 行、原始 gold 及其提示前缀，打包 PyTorch 评测器和 Linux amd64 严格解析器。解析器由 `scripts/legacy_reason_parser/main.go` 直接调用项目现有 Go 函数。每次贪心决定的 EOS、换行或长度截断均写入逐题输出。每个题包分别报告历史子串、严格直答、严格 proof、允许推导的规范终端答案，给出三类混淆矩阵、类别占比、全体单类、全场景正确、三态同时正确、真实回答前缀下的答案位 CE。配对结果同时报两题都对和预测是否为同一有效标签。跨度不同的包保留各自分母。

压缩包在 `out/legacy-size-info-frozen-v1/legacy-size-info.tar.xz`，985,704 字节，SHA256 `8b0df1b6e179722314595e3520e47a88c254cca5f684f253e014497ea51dd1c8`。manifest SHA256 `2575b333c80a723c3070f1e717353fd1e12eb0b5b5042113b55865c03fcd2cd4`。内含每份源输入、判分器、persona 与模型实现的校验和。评测输出另锁定每个权重的 SHA。

```bash
tar -xJf legacy-size-info.tar.xz
python -u legacy-size-info/eval_legacy_size_info.py OUT BASELINE.json CANDIDATE.json
```

每个权重写一份 `mN.jsonl` 原始输出和 `mN.summary.json`，随后以第一个模型为基线输出 `delta_percentage_points.json`。只给一个权重也可运行。输出目录必须为新路径。

## 验证与状态

本地 CPU 全量重放 1,200 行，旧信息权重 SHA 为 `f558c7124b661fd2f06dcc49142668b80b582f03fd67155251bc34c354ccca0d`。公开信息 dev 200 题和 test 400 题的生成文本、严格解析标签、逐题对错均与原项目保存的 Go 输出逐项一致。严格 proof 正确分别为 127/200 和 228/400。test 用允许推导的规范终端答案得到 253/400，历史宽松子串得到 260/400，说明三个分数需使用各自的口径。全部逐题证据在 `out/legacy-size-info-cpu-reference-v1/m0.jsonl`，SHA256 `067ad2d780fadfc5dd84280b0be46a7b658186edee49914ca9ae3525fa0ba248`。新增 Go 命令通过构建、vet 和包测试。

回归工具和原口径复现已完成。本文的 64 维参考结果用于验证评测，不代表 20M 基线或混合训练候选的效果。训练前后遗忘结论需以相同题包和相同口径比较两个实际权重。
