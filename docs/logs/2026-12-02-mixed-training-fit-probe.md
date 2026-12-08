# 混合训练课程的四项训练文件拟合探针

日期为 2026-12-02，时区 Asia/Shanghai。

## 问题与根因

诊断题改变名字、问法、关系结构时，分数低既可能来自迁移失败，也可能是训练文件里的任务尚未拟合。现有名字诊断不能直接读取这四种训练文件的原始分组。需要在查看后续快照成绩之前冻结同题探针，在多个快照上用相同样本复核。

## 处理

`scripts/eval_mixed_train_fit.py` 核对训练语料 manifest、实际 messages、组编号与完整场景。以 seed 20261215 在每份来源文件的排序场景 ID 中独立、均匀、无放回抽 100 个场景。基本名字绑定保留抄写、名单序号、左侧、右侧、较大者、较小者六种任务。比较题带齐 base、单边反转，以及该场景原有的 rename 或 short 三态组。伙伴检索调用既有选择器，保留每场景 42 行。

| 来源 | 场景 | 行数 | 冻结子集 SHA256 |
|---|---:|---:|---|
| train-binding | 100 | 600 | `1a3a71daac056d02a75d64f9e20de44f3c19c04d00f087e58d0867ad2072ea61` |
| train-hops1 | 100 | 681 | `8c3c082beb268f7e1ff62a08d4f27d28cc4dbd56f6a0d23127d0c768ab870731` |
| train-hops2 | 100 | 753 | `eb40f6f5cf8b02d3426d91c693a6d21573fe5dfbc1bd515e24bc7221738e1d9a` |
| partner/train | 100 | 4,200 | `8d58792aea5ccc1412f3a18d00e6235fa022ff287f3017afee91ec6d75c959d5` |

冻结目录 `out/mixed-training-fit-frozen-v1`，顶层 selection.json SHA256 `74f8cb907b0b04916fa3c60b233aeeaaada766864d7e5b207bfa993e978c6c08`，记录所有来源 SHA 和样本构成。训练文件成员资格不能推出某个优化步骤实际抽到该行。本探针没有把训练文件样本命名为 optimizer-presented。

## 评测口径与证据

四类样本共用 `eval_binding_multihop.measure_chunk` 的贪心生成、真实终止 token 和条件交叉熵。比较题另报三候选条件 CE、同一事实下三个答案同时全对、改一条边后同一查询成对全对、成对换名的符合项与支持数。六类名字任务单列，另报左右、大小、抄写与名单序号各自成对正确和整个场景全对。伙伴检索使用其已有变体和歧义指标。每项保存完整原始 token 和标签、输入 SHA 和分组汇总。

```powershell
python scripts/eval_mixed_train_fit.py freeze --course data/reasoning-diagnostics/entity-binding-curriculum-v1 --partner data/reasoning-diagnostics/name-partner-binding-v1 --scenes 100 --seed 20261215 --out out/<new-fit-selection>
python -u scripts/eval_mixed_train_fit.py eval --selection out/mixed-training-fit-frozen-v1 --model <checkpoint.json> --persona data/persona/rabbit.json --tools tools --device cuda --batch-size 32 --tokens 32 --out out/<new-fit-score>
python -X utf8 -m unittest discover -s scripts -p test_eval_mixed_train_fit.py -v
```

两项回归测试通过，覆盖六角色场景、缺失变体拒绝、三态整组计分、换名及短链支持分母、单边翻转后同问的正确率。CPU 版 PyTorch 2.15.0+cpu 通过正常评测入口，从冻结样本中每项只取一个完整场景执行，共 6/6/9/42 行。旧检查点 SHA `f558c7124b661fd2f06dcc49142668b80b582f03fd67155251bc34c354ccca0d`，逐项严格答案和停止正确分别为 0/6、0/6、1/9、0/42。原始 smoke 在 `out/mixed-training-fit-cpu-smoke-20261202/`。这些小样本只证明接口和度量可以运行。

## 状态

已解决缺少同源训练题对照的问题。训练快照的分数应基于完整四份冻结样本；严格生成、局部条件 CE、同场景成对结果分别解读。
