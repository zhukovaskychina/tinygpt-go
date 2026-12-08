# 教师强制姓名字符的注意力定位

日期为 2026-12-02，时区 Asia/Shanghai。

## 问题与处理

开放姓名生成错误可来自取错实体、在正确实体中错位，或语言模型的输出层未给正确字符足够概率。仅凭整名正确率无法区分这些现象。新增 `scripts/probe_name_attention.py` 读取冻结的训练题和普通 GPT 权重，以原模型的 Q、K 投影及因果掩码测量每层每头。任务的模型层面根因仍待指定快照的完整测量。

以 `torch_train.encode_row` 生成含 BOS、persona、问答前缀和原生任务标签的实际序列。复用 `name_attention_objective.alignment` 验证题目句法、回答以及实体边界。输出第 j 个姓名字符的查询位置在该字符前一格，其可见前缀包括此前真实回答字符。全部 600 题中每个目标名只有一次独立的完整实体提及，58 题还在其他较长字符串中出现相同的整段字面串。1,656 个目标字符中，有 447 个也出现在错误的来源位置。程序可累计多个完整提及的概率。模型的正常前向不作修改。

## 指标

两个分母分别是当前查询可见的全部位置和题目证据里的所有实体字符。每个分母报告投向正确姓名同一字序位置的总概率、最大注意力位置命中率，以及均匀随机选择位置时的命中概率。另报看向全部实体的概率、错到相邻字符、错到同名其他位置、错到其他实体和错位同字。每个桶同时记录真实下一个字符的全词表 CE、预测错误种类、各头命中与未命中时的 CE 和分母。每个字符等权，首字与后续字符分开。最高注意力头的排序仅用于探索；观测相关性不能确定某个头的因果贡献。

## 输入与复核

冻结目录 `out/mixed-training-fit-frozen-v1`，注册表 SHA256 `74f8cb907b0b04916fa3c60b233aeeaaada766864d7e5b207bfa993e978c6c08`，姓名文件 SHA256 `1a3a71daac056d02a75d64f9e20de44f3c19c04d00f087e58d0867ad2072ea61`。100 个场景中，直接抄写首字和后续字符有 100/178 个；左右、大小及序号五种角色各有 100 个首字、174–178 个后续字符。脚本 SHA256 `66a76438c454bdb70b133eb242d045fea71744b231a6629f910684476d63d23c`。

```text
python -m unittest discover -s scripts -p test_probe_name_attention.py -v
python -u scripts/probe_name_attention.py --model <checkpoint.json> --persona data/persona/rabbit.json --selection out/mixed-training-fit-frozen-v1 --tools tools --device cuda --batch-size 16 --out <new-dir>
```

两项 CPU 测试通过。手造均匀头在两个查询的全前缀正确概率分别为 1/4 和 1/5，在两个字的实体范围内均为 1/2。另测试嵌套名、重复完整名、persona 重名、因果掩码和查询右移，记录注意力前后的原始 logits 逐项相等。

CPU 烟测使用旧 64 维检查点 `f558c7124b661fd2f06dcc49142668b80b582f03fd67155251bc34c354ccca0d`，处理两个完整场景、12 题、36 字。与独立既有拟合探针的 21 个重合字符逐项比较，CE 最大绝对差 0.00000382。全域目标概率与“全域实体概率 × 实体内目标概率”最大绝对差 0.000000030。烟测文件在 `out/name-attention-cpu-smoke-20261202-v1`，其中 raw.jsonl 保留查询位置、词表预测和备选来源，heads.npz 按字符×层×头保存测量，summary.json 提供独立场景数和各条件分母，inputs.json 锁定全部输入。状态为工具验证完成，目标快照结果由执行端另行留档。
