# 2026-12-06 v8：LCCC 多轮 chat 接入

## 问题

v6 的 chat 训练数据全是单轮（13,509 行），评测也是单轮；模型没有多轮对话训练信号。需要补多轮 chat，同时不破坏已有六能力。

## 数据

- 源：LCCC-base（清华 CDial-GPT），多轮子集。
  - 下载：`hf-mirror.com/datasets/silver/lccc`，`lccc_base_train.jsonl.gz` 370MB，SHA256 `2162e0ed923fba62329cabf7e1493fbe59248afc94a62508e4abdea61e624627`；valid SHA `5cc27e7a…`。
  - 转换：`scripts/build_chat_multiturn_lccc.py`（gzip JSONL 的 turn 列表 → `messages`）。
  - 过滤：1–4 轮往返、偶数 turn；每 turn 2–80 字、总长 20–400；无 URL/@/#/【】/换行；无 5 连重复字符、脏话黑名单；无第一人称身份声明（防止与人设冲突）；**所有字符必须在 init 词表内**（第一版因 `咎` 不在 5,190 字表内失败，v2 已修）。
  - 去空格：LCCC 是分词形式，按 CJK 边界去掉词间空格。
  - 规模：train 20,000 / dev 1,000；turn 数 4–8（中位 4），总长中位 46。
  - SHA256：`chat.train.jsonl` `ffc2cb36a57472f213dd5be888d9e6cac6bb1a77d1110a1b926c51b40abc2da8`；`chat.dev.jsonl` `d8daf3ac46143d78f6d9ddeabb329f7432481160f187c4efcf446e892c94ebeb`。
- 混合：`/root/autodl-tmp/p0-pilot-20261206-v8/data/mix.jsonl`
  - 209,785 行，SHA256 `1428ff8a217175c89cfb437c1ee1679e6722d86be43c628778a0b54b5e56690f`，replay 0.28。
  - chat 总权重保持 0.12：`chat.p1` 0.06 + `chat.mt` 0.06；其余权重与 v6 相同。
- 初始化：`mixed-2026-12-05-120249-comprehensive-balanced-course.json`，SHA `a7612171…`；`deployment=false`。

内容说明：LCCC 是微博/日常闲聊，含成人话题；按用户 2026-12-06 的决定保留，不做儿童安全过滤，只做脏话/身份冲突/词表过滤。

## 训练

| 项 | 值 |
|---|---|
| steps × batch | 22,000 × 32 |
| epochs（混合行） | 22000×32÷209,785 = **3.36** |
| lr / seed | 1e-4 / 20261206 |
| 额外损失 | UL 0.1、标点 ×3、EOS ×4（同 v6） |
| max-seq | 8192（实际最长 1512，0 截断） |
| 输出 | `/root/autodl-tmp/p0-pilot-20261206-v8/data/p0-pilot-run8.json` |
| 日志 | `/root/runs/p0-pilot-20261206-v8.log` |
| 启动脚本 | `scripts/p0-pilot-v8-launch.sh` |
| deployment | false |

## 评测

- 新增 `chat_mt` 集：LCCC dev 前 100 段（未参与训练），多轮 rolling，按最后一轮精确匹配/rubric 统计；`EVAL_DIR=/root/autodl-tmp/chat-multiturn-20261206/eval`。
- 两套解码：纯贪心；essay-best（penalty 1.3 + no-repeat 4-gram）。
- 其余六项与之前同一 retention 100 题。
- v6 多轮基线（同一 chat_mt 100 段）：exact **0/100**，rubric **51.0**（贪心）/ **53.4**（best）。说明单轮模型零样本多轮能力接近没有。

## 结果

v8 权重 `p0-pilot-run8.json`，`finished_at=2026-12-06T21:47:40+0800`，末步 `loss=0.8583 ul=0.2659`；`deployment=false`。

| 能力 | v6 贪心 | v8 贪心 | v6 best | v8 best |
|---|---:|---:|---:|---:|
| math | 55 | **57** | 52 | **54** |
| reasoning | 80 | 80 | 80 | 80 |
| chat（单轮） | 50 | **46** | 51 | **46** |
| chat_mt（多轮） | 51.0（exact 0） | **51.3（exact 0）** | 53.4（exact 0） | **51.9（exact 0）** |
| essay rubric（截断） | 90.41（49） | 89.94（61） | 100（0） | 100（0） |
| tools full/final | 64/64 | **68/69** | 63/64 | **66/67** |
| cot | 41 | 41 | 39 | 39 |

结论：**多轮 chat 没有实质提升**（rubric 51.0→51.3，best 53.4→51.9，exact 始终 0）；单轮 chat 50→46（chat.p1 权重减半），tools +4。

### 根因诊断

teacher-forcing CE（assistant token，100 行）：

| 数据 | v6 | v8 |
|---|---:|---:|
| chat_mt dev | 6.7758 | **4.1971** |
| chat_mt train（200 行） | — | **4.0673** |
| chat.p1 dev | 0.4656 | 0.5003 |

train CE 4.07 ≈ dev 4.20，**是同分布欠拟合**，不是格式错误或过拟合。v8 在 chat_mt 上的样本仍然输出通用短句（“你也是我的”）或复读，说明 2.1 epoch、权重 0.06 的曝光不足。

## 状态

未解决：v8 证明“加多轮数据”方向可行（CE −2.58），但曝光不够，rubric 未提升。下一步 v9：从 v8 续训，chat.mt 权重提到 0.15，12k 步（约 2.9 个额外 epoch），其余能力回放；训练后复查 CE、chat_mt rubric 和六能力。
