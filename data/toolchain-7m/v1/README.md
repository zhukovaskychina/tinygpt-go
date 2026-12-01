# toolchain-7m v1

多轮工具调用课程：每段对话两次工具调用（或一次错误 + 一次恢复），第一次调用后模型必须在新一轮里继续使用真实结果。

## 规模

| 类型 | 训练 | 开发 | 泛化 | 设计 |
|---|---:|---:|---:|---|
| temp-compare | 35,413 | 2,050 | 1,942 | 城市 A 气温 → 城市 B 气温 → 「哪里更热？」 |
| weather-followup | 32,624 | 1,850 | 1,766 | 城市 A 天气 → 「那城市 B 呢？」→ 城市 B 天气 |
| math-chain | 35,382 | 1,884 | 1,924 | `a乘b` → 「再加 c 呢？」→ `add(上一结果, c)` |
| error-recover | 6,251 | 329 | 343 | 未知城市报错 → 「那城市 X 呢？」→ 真实天气 |
| **合计** | **109,670** | **6,113** | **5,975** | |

- 文件：`train.jsonl`、`dev.jsonl`、`gen.jsonl`、`eval.jsonl`
- `eval.jsonl`：100 段，每类 25 段
- 体积约 55 MB
- 构建脚本：`scripts/prepare_toolchain.py`

## 新增工具

| 工具 | 参数 | 返回 |
|---|---|---|
| `get_temperature` | `city` | 整数摄氏度（-10 到 40） |

宿主需要实现这个工具；它和 `get_weather` 共用 24 个城市。

## 格式

```json
{"kind":"temp-compare","messages":[
  {"role":"user","content":"【工具】上海今天气温多少度？"},
  {"role":"assistant","content":"调用：{\"name\":\"get_temperature\",\"arguments\":{\"city\":\"上海\"}}"},
  {"role":"user","content":"结果：28"},
  {"role":"assistant","content":"上海今天28度。"},
  {"role":"user","content":"那北京呢？"},
  {"role":"assistant","content":"调用：{\"name\":\"get_temperature\",\"arguments\":{\"city\":\"北京\"}}"},
  {"role":"user","content":"结果：31"},
  {"role":"assistant","content":"北京今天31度。"},
  {"role":"user","content":"哪里更热？"},
  {"role":"assistant","content":"北京更热。"}
]}
```

最后一轮不调用工具，必须从历史里取出两个温度比较。

## 校验

- 121,858 行：消息数为偶数、8–10 条、前缀只出现一次、词表覆盖全部通过，错误 0。
- 同一 seed 重新生成全部对话，文件中所有行都能找到，缺失 0。
- 5,000 行工具调用抽样：JSON 可解析、工具名合法、`结果：` 紧跟调用、加减乘结果重算一致、气温在 -10–40，错误 0。

## 与混合语料的关系

`train.jsonl` 已并入 `data/mixed-7m/v1` 的工具池。工具池从 284,767 增至 **394,437**，300,000 行训练覆盖约 0.76 倍池子。工具泛化集加入本包的 `gen.jsonl` 后从 217 增至 6,192。

## 注意

- 多轮工具仍限定为两个工具调用；三工具以上、条件分支（看天气再决定算不算）还没有。
- `get_temperature` 是模拟工具，宿主必须实现为确定性的整数返回。
- 错误恢复只有 6,251 段不同对话，因为「未知城市 × 城市 × 天气 × 问法」的组合有限。
