# 2026-11-30 阶段 5 语料：CMRC 2018 下载与词表过滤

## 问题

计划阶段 5（中文阅读理解）此前状态是"本机没有语料"。本记录补上数据获取与转换，
并把"到底缺什么"量化。

## 处理

1. 从 `https://github.com/ymcui/cmrc2018` 的 `squad-style-data/` 下载
   `cmrc2018_train.json`（7,408,757 字节）、`cmrc2018_dev.json`（3,299,139）、
   `cmrc2018_trial.json`（800,221）到 `data/external/cmrc2018/`，同时保存仓库的
   `LICENCE`（Attribution-ShareAlike 4.0 International，即 **CC BY-SA 4.0**）。
2. 新增 `scripts/prepare_cmrc_filtered.py`：转成项目的 dialog JSONL，
   user = 短文 + 问题，assistant = 抽取式答案。
3. 按"上下文 + 问题 + 答案全部可被 `data/vocab/unified-v1/vocabulary.txt` 表示"过滤。

## 关键数字

| 项 | 值 |
|---|---:|
| CMRC 全文字符数 | 5,966 |
| 不在 4,159 词表内的字符 | 2,218（37.2%） |
| train 保留 | **1,523 / 10,142（15.0%）** |
| dev 保留 | **454 / 3,219（14.1%）** |
| 上下文+问题长度 中位数 / 最大 | 469 / 1,016 字符（train） |

长度全部远小于 4,096 上下文预算，所以**限制不是窗口，而是词表覆盖**。

## 证据

- 原始文件 SHA256 前 16 位：train `5497aa2f81908e31`、dev `e9ff74231f05c230`、trial `f3fae95b57da8e03`
- 过滤后：`data/cmrc-filtered/v1/{train,dev}.jsonl`，SHA256 见同目录 `manifest.json`
- 样例：`CMRC 的答案在短文中逐字出现`（已抽查，`answer in context = True`）
- 来源与许可已写入 `data/SOURCES.md`

## 状态

**数据：部分解决**（可用的 15% 子集已就绪）。**能力：未开始**，未训练、未评测。

## 未解决与下一步

1. **完整 CMRC 需要更大词表**：要覆盖 5,966 字需扩到约 6,000，或启用字节回退（每字 3 token，
   上下文会膨胀到约 3,000 token，仍在 4K 内但训练变慢）。这是一个需要单独决策的词表问题。
2. **判分口径**：当前用逐字相等，未做标点/繁简归一化，比分偏保守；正式评测前应冻结归一化规则。
3. **阅读任务尚未进入统一语料**：`data/unified-corpus/v1` 只有 persona/elementary/essay/reasoning
   四类，加入 reading 需要重新生成语料并重训。
