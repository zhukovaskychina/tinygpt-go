# 2026-12-03 离线时钟、天气工具覆盖缺口与最小补充

日期：2026-12-03（Asia/Shanghai）。状态：目标覆盖缺口已定位；新增候选已程序核验，未训练、未做学生模型评测，`training_ready=false`、`deployment=false`。最终课程由主任务按固定 tools 4% 配额替换选取，不把本目录自动追加进冻结训练清单。

## 问题与根因

统一 `data/planning-tools-course-v1/tool-contract-v2/train.jsonl` 的 8311 行中，schema 出现不等于 assistant 学过该工具调用：时钟 schema 出现 1024 行，真实时钟调用为 **0**；天气 schema 出现 1993 行，真实天气调用 **84 次全部失败**，没有成功查询和忠实答复目标。旧六矩阵已打开 tools100 有时钟 10、天气 23 题，直接用该训练覆盖宣称旧工具保留没有依据。

对每条实际 assistant call 用离线 executor 重新执行，并逐字典比对真实 wire tool result；没有从 family、oracle_trace 或 schema 干扰项推测目标。`out/balanced-course-training-20261203/tool-clock-weather-coverage-v1/report.json` 与 `target-replay.jsonl` 保留 8311 行的来源行 SHA、实际调用、结果和最终回答。188 行无调用；8123 行至少一次调用。前置澄清/纠正是后续实际 user 轮出现在首个调用之前的结构计数，不能当作所有轮次语义审稿。

| operation | calls | success | failure | 涉及场景 | 最后调用后答复场景 |
|---|---:|---:|---:|---:|---:|
| multiply | 4822 | 4762 | 60 | 4417 | 1817 |
| subtract | 2660 | 2600 | 60 | 2630 | 2630 |
| add | 1637 | 1637 | 0 | 1637 | 887 |
| search | 1760 | 1710 | 50 | 1735 | 325 |
| price | 1940 | 1850 | 90 | 1910 | 660 |
| stock | 1440 | 1350 | 90 | 1410 | 1010 |
| schedule | 310 | 250 | 60 | 280 | 280 |
| reserve | 490 | 400 | 90 | 460 | 460 |
| weather | 84 | 0 | 84 | 54 | 54 |
| time | 0 | 0 | 0 | 0 | 0 |

8311 冻结 train SHA256：`4954dd2b0efbe001c966128e343f8e07054cd88ca3a7c9901992be2b42d00c78`；worlds SHA256：`c8bde6a5f67c81c94ec7260cb3177a4f771adf3cadea7ae5b39a37a28c43bd26`。源文件均未修改。

## 处理与实际范围

新增 `scripts/build_clock_weather_retention.py`、独立 `scripts/validate_clock_weather_retention.py`、`scripts/test_clock_weather_retention.py`，生成新目录 `data/clock-weather-retention-v1`：

| split | 行数 | weather 成功/失败 | time 成功/失败 | 天气/时钟澄清 |
|---|---:|---:|---:|---:|
| train | 600 | 280 / 20 | 298 / 2 | 40 / 40 |
| opened-dev | 120 | 56 / 4 | 60 / 0 | 8 / 8 |

澄清包含在成功计数内。天气缺城市必须先询问；时钟的澄清样本先明确要时钟还是天气，时钟操作仍为已注册的无参数查询，不虚构时区或网络 API。时钟两条缺失夹具失败共享一个 fact，因此 train 是 **599 个不同目标事实**，不是 600 个新事实；每正式选入行 1–2 次时，该共享失败 fact 最多 4 次目标曝光。其余世界、辅助干扰记录不计作已监督事实。

全是固定离线模拟记录，用户请求和 schema context 都明确该来源；没有实际网络天气、真实当前时钟或新科学知识声明。不同城市、天气状态与不同时钟记录是独立 fixture 状态，不是自然世界泛化证据。train/opened-dev 的 world ID、目标 fact、学生名及全部 schema 工具名均零交集。dev 是已经打开的开发集合。

每行保留 `source_document_id`、`source_world_sha256`、`fact_id`、明确 source_facts、标准 call_id JSON、wire tool role 和 lossless Go adapter 映射。所有实际 user/assistant 文本及 schema context 无六 TASK_LABELS。停止合同为 assistant 每条内容后换行、全 dialog 末 EOS，对应 `eos_or_newline_response_boundary`，不把换行称为 EOS。

train 字符计数（未加 persona）：565030；监督字符计数（assistant 内容+newline、最后 EOS）：50415；最长 dialog 998 字符。dev 相应 116370 / 10428 / 1014。这里是字符级计数，未假装已使用主任务最终冻结词表；加 128 字符 persona 预留仍在 context2048 内，最终 packer 仍须按实际 persona/tokenizer 复核。

`eval_planning_tools.py` 只新增按明确 schema description/parameter 声明绑定的天气别名参数和时钟声明，以及从 world 读取 execution_fixtures。没有按名字、用户题型、family 或 expected_trace 路由。错误城市的实际调用只得到该城市的夹具；缺少记录返回 unavailable，不回退金标、联网或系统时间。

## 证据与验证

独立 oracle 不 import builder、闭环 executor 或其 schema binder；它从实际 user 指定城市、真实 world fixture、时钟文本、call/tool 链接重新核验内容与最终答复。错误城市、漏参数、错 result、虚构实时 final、错 call_id 的 mutation 均拒绝；测试重新编码 Go carrier，避免仅由陈旧映射触发失败。

命令：

```powershell
python -m unittest discover -s scripts -p test_clock_weather_retention.py -v
python -m unittest discover -s scripts -p test_eval_planning_tools.py -v
python scripts/build_clock_weather_retention.py --audit-source data/planning-tools-course-v1/tool-contract-v2/train.jsonl --worlds data/planning-tools-course-v1/tool-contract-v2/train.worlds.jsonl --audit-out out/balanced-course-training-20261203/tool-clock-weather-coverage-v1
python scripts/build_clock_weather_retention.py --out data/clock-weather-retention-v1
```

新 tests 6 项、原闭环 tests 14 项通过。实际已写出的 720 行再次独立核验；720 个用参考字符串 scripted generator 驱动的闭环均执行自有 world 并通过，**这只是 `NOT_A_MODEL_EVAL` 的 codec/executor 测试**，不能算学生内容分、工具选择能力或任务交付。完整 prompts、实际 calls/results、newline stop 和逐步输出保留在 `out/balanced-course-training-20261203/clock-weather-implementation-v1/scripted-closedloop.jsonl`；独立逐行 oracle receipts 与代码 SHA 见同目录。

train SHA256：`658b91a938f2ab4cc21956264b84dfae5bb0378281353b31f698f39f490b0a48`；train worlds：`9e37e75cec7857d7920cdfeee97d3e6e5d1c1c9949a9d907a6df9f403771f126`；dev：`c1508c4d67175b52a9369b3b0b90ddd8473d8949670f1b74abb61bcf45334a18`。全部文件 SHA 见 manifest。闭环脚本本阶段 SHA：`1fd9328e821edbce56cca4fc30f6ce902e677f6e490b636b8db9af94037c7ec2`。

没有加载任何 checkpoint、没有 GPU/teacher/model 推理，没有改冻结 8311、eval100 或生产模型。仍需主任务审阅自然问法、按 tools 配额有限选入，并在将来的同一候选权重上做真实闭环与六能力验收。
