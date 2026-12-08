# 无标签聊天/作文/工具：第二轮有界补训结果

## 日期

2026-12-03

## 问题

第一轮有界补训（`natural`）工具闭环 8/20，仍不合格；用户批准第二轮，重点 `multiply` 和作文。第二轮沿用无标签要求，不扩单位、不改容量。

## 数据与预算

- 初始化：第一轮 `natural` 候选  
  `/root/autodl-tmp/natural-trial-20261203/out/candidate.json`  
  SHA256 `9f5c50f4d00c7be13d4dc852cd1f948133284f82c1a69049dd8f0dff20342091`。
- 新数据：`data/natural-chat-tools-round2-v1/train.jsonl`
  - 27,614 行：multiply 18,000、chat 6,000、essay 3,614；
  - 全无标签；源 SHA256 `5bc2d9c223d10284e94556f234c59e22eaaaaaf553716824493f3f4e9ef87e42`。
- 回放：**去标签六能力** `data/multihop-six-replay-untagged-v1/replay.jsonl` 24,000 行，六类各 4,000，SHA256 `b3a23eaa9bd749c77fce71077d2806f2c9cccd4ccf3dc1760b8874a82c76d526`。
- 1,500 更新、batch 60、unseen-first、40% 回放、max-seq 1024、lr 1e-4、bf16、seed 42；GPU 5.3 分钟。
- 检查点：`/root/autodl-tmp/natural-trial-round2-20261203/out/candidate.json`  
  SHA256 `8a88777368b74d50e5a461f800ae4627e3e2c45f016fd9b6c20abcee5bf838ca`，`deployment=false`，完成 `2026-12-03T14:02:32+08:00`。
- 覆盖：54,000 次新行抽取，27,614 唯一行（1–2 次/行），未见率 0；回放 36,000 行。

## 试用结果

同一无标签 10 chat / 3 essay / 20 tool / 5 no-tool，参数期望单独计分：

| 指标 | natural（第一轮） | round2 |
|---|---:|---:|
| 工具闭环 | 8/20 | **4/20** |
| 工具名匹配 | 11 | 5 |
| 参数正确 | 13 | 7 |
| 执行成功 | 10 | 5 |
| 误调用 | 0 | 0 |

round2 工具细节：add 约 1/7 闭环、multiply 0/7、get_time 3/6。multiply 仍输出 `mul`/JSON 断句；多数 add 请求直接答数不调用工具。

聊天仍只有部分切题（年级/爸爸/城市/微积分拒答），笑话、颜色、普通闲聊偏题或重复。作文三条仍不可用：反问、过短、重复。

无标签六能力：math 4、reasoning 76、chat 31/72.50、essay rubric 76.21（截断74）、tools rolling 26、cot 42。没有单位能力；rubric 不能替代作文内容验收。

## 结论

1. **第二轮没有改善，反而把工具闭环从 8/20 降到 4/20**；multiply 仍未被学会，add 的调用率下降。
2. **去标签回放本身没有造成可见能力提升**；工具/作文问题仍在监督与目标格式，不是标签。
3. **不能交付**：工具门 18/20、作文内容、chat 基本可用均未达到；没有单位能力。
4. **第二轮授权已用完，不自动开第三轮**。若继续，需要新的明确授权和新的数据/目标设计，不能只是重复同一配比或盲目加步数。

## 状态

第二轮失败；候选 `deployment=false`，未改生产权重，未提交。

证据：

- `out/natural-trial-round2-20261203/run.json`
- `out/natural-trial-round2-20261203/raw.jsonl`
- `out/natural-trial-round2-20261203/summary.json`
- `out/natural-trial-round2-20261203/six-abilities-round2-natural.txt`
- `data/natural-chat-tools-round2-v1/train.jsonl`
- `data/multihop-six-replay-untagged-v1/replay.jsonl`
