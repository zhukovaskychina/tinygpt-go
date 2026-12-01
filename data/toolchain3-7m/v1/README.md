# toolchain3-7m v1

三工具调用课程：每段对话三次工具调用，最后一次回答必须综合前面多个真实结果。

## 规模

| 类型 | 训练 | 开发 | 泛化 | 设计 |
|---|---:|---:|---:|---|
| three-math | 26,837 | 1,539 | 1,568 | `a乘b` → 再加 c → 再乘 d |
| temp-sum | 26,532 | 1,510 | 1,485 | 城市 A 气温 → 城市 B 气温 → 两个气温相加 |
| fact-gather | 21,651 | 1,263 | 1,239 | 城市气温 → 城市天气 → 当前时间 → 一句话汇总 |
| error-recover-two | 8,899 | 490 | 506 | 未知城市报错 → 城市 A 天气 → 城市 B 天气 → 两句汇总 |
| **合计** | **83,919** | **4,802** | **4,798** | |

- 文件：`train.jsonl`、`dev.jsonl`、`gen.jsonl`、`eval.jsonl`
- `eval.jsonl`：100 段，每类 25 段
- 体积约 40 MB
- 构建脚本：`scripts/prepare_toolchain3.py`

## 工具集

`add`、`multiply`、`get_time`、`get_weather`、`get_temperature`。宿主需要实现全部五个。

## 格式

```json
{"kind":"temp-sum","messages":[
  {"role":"user","content":"【工具】上海今天气温多少度？"},
  {"role":"assistant","content":"调用：{\"name\":\"get_temperature\",\"arguments\":{\"city\":\"上海\"}}"},
  {"role":"user","content":"结果：28"},
  {"role":"assistant","content":"上海今天28度。"},
  {"role":"user","content":"那北京呢？"},
  {"role":"assistant","content":"调用：{\"name\":\"get_temperature\",\"arguments\":{\"city\":\"北京\"}}"},
  {"role":"user","content":"结果：31"},
  {"role":"assistant","content":"北京今天31度。"},
  {"role":"user","content":"两个气温加起来是多少？"},
  {"role":"assistant","content":"调用：{\"name\":\"add\",\"arguments\":{\"a\":28,\"b\":31}}"},
  {"role":"user","content":"结果：59"},
  {"role":"assistant","content":"28加31等于59度。"}
]}
```

第三次调用的两个参数都来自前两轮的真实结果，不能从问题里直接读出来。

## 校验

- 93,619 行：全部 12 条消息、前缀只出现一次、词表覆盖全部通过，错误 0。
- 同一 seed 重新生成全部对话，文件中所有行都能找到，缺失 0。
- 5,000 行工具调用抽样：每段恰好 3 次调用、JSON 可解析、工具名合法、`结果：` 紧跟调用、加减乘结果重算一致、气温在 -10–40、天气/时间在集合内，错误 0。

## 与混合语料的关系

`train.jsonl` / `dev.jsonl` 已并入 `data/mixed-7m/v1` 的工具池。工具池从 394,437 增至 **478,356**，300,000 行训练覆盖约 0.63 倍。工具泛化集加入本包 `gen.jsonl` 后从 6,192 增至 10,990。

## 注意

- 三次调用仍是固定顺序；条件分支（看天气再决定算不算）还没有。
- 错误恢复只有 8,899 段不同对话。
- 多工具结果汇总只到「两三个事实拼一句话」，没有推理步骤。
