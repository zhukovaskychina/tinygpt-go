# Chat 语料 v2 重训与六能力对比

- 日期：2026-12-06
- 类型：训练（单权重，`deployment=false`，未覆盖已发布产物）

## 问题

12-06 的 P0+P1 pilot（v1）把 math/reasoning/tools/cot 大幅推高，但 chat 从冻结基线的 45 掉到 36（−9，超过 5 点回归），交付验收未通过。v1 chat 失败的主因不是内容不会，而是同一语义的措辞与评测 gold 不一致，精确匹配判错。

## 根因

v1 的 chat 池在合成 persona/unknown 行时，把“同族随机问题”和“同族随机答案”独立配对。例如“你是谁”可能配到“我叫X。”，也可能配到“我叫X，在上海读小学三年级。”；未知学科问题在 7 种“不会”说法里随机选。评测要求每个问题模板对应特定答案形式，随机配对教模型在多个合法措辞里随机挑，精确匹配命中率被摊薄。

v1 chat 池还有两个结构问题：persona 只占 560/25,000（2.2%），而 retention 100 题里 persona 占 35%；knowledge 的判定把“微积分”误分到 knowledge，unknown 池被稀释。

## 处理

1. 新增 `scripts/build_chat_alignment_v2.py`，输出到新目录 `data/chat-fix-20261206/v1/`（`deployment=false`）。
2. 只使用 `data/mixed-7m/v1/train.jsonl` 里真实的（问题，答案）配对；同一归一化问题若有多个答案，保留出现最多的那个。
3. 扩展样本只在问题开头/结尾加“小兔，/告诉我一下，/我想知道/能不能告诉我，/请问”等前后缀，答案保持不变；不再随机配答案。
4. 过滤：unknown 只保留与 retention 同类的 7 种“不会”答案；答案长度 ≤200；拒绝 `【】`、换行、U+FFFD。
5. 配额按 retention 100 题的实际分布重排：unknown 目标 9,600、受真实配对容量限制实际 7,378；knowledge 1,050、persona 2,641、math 2,250、other 500；总 13,819 行。与评测问题零重叠。
6. `scripts/mix_p0_pilot.py` 增加 `--chat-train` 覆盖；其余 P0/P1/回放池、权重、步数、初始化全部保持 v1 不变，只替换 chat 池。
7. 新增 `scripts/p0-pilot-v2-launch.sh`，`--max-seq 8192`。

chat v2 规模：

| 家族 | 行数 |
|---|---:|
| name | 630 |
| grade | 507 |
| city | 421 |
| father | 1,083 |
| unknown | 7,378 |
| knowledge | 1,050 |
| math | 2,250 |
| other | 500 |
| 合计 | 13,819 |

## 训练记录

| 项 | 值 |
|---|---|
| 数据 | `/root/autodl-tmp/p0-pilot-20261206-v2/data/mix.jsonl`，186,505 行，SHA256 `1280dbf8b7a0b37ed9499a977655d552cd1847425084b1bc9ec257ffc72df5d5` |
| 初始化 | `mixed-2026-12-05-120249-comprehensive-balanced-course.json`，SHA256 `a7612171bfbc69ed310884fdc96279eb1fd121ce5aac389f1dd307c5b06b16d7` |
| 步数 / batch / lr | 20,000 × 32，lr 1e-4，seed 20261206，aux 0.5，`--max-seq 8192` |
| epoch | math 3.36、reasoning 3.29、tools 3.60、cot 4.27、essay 8.45、chat 5.09；全混合 3.43 |
| 回放 | 旧格式 0.30（70,167 行），排除 `tools.old`/`math.old`/`reasoning.old`/`math.new`/`reasoning.new`/`tools.new`/`essay.new` |
| 训练内核 | PyTorch（3 号机 RTX 6000D），未用 Go `-fast-kernel` |
| 序列 | 最长 1512、mean 144.9、`truncated_rows=0/186505` |
| 耗时 | 3,217.3s（约 54 分钟）；末步 loss 0.5900；`final_loss=0.5574965476989746` |
| 输出 | `p0-pilot-run2.json`，475 MB，SHA256 `c30348c7478b951401c4568c4333379a82dd1f77e3316a350b1282340cc733e1`，`finished_at=2026-12-06T14:59:21+0800`，`deployment=false` |
| 日志 | `/root/runs/p0-pilot-20261206-v2.log`；评测 `/root/runs/p0-pilot-eval-v2.log` |

## 六能力对比（retention 100 题/能力）

| 能力 | 冻结基线 12-04 | init 12-05 | v1（12-06） | v2（本次） | vs 基线 | vs v1 |
|---|---:|---:|---:|---:|---:|---:|
| math 精确 | 0 | 8 | 56 | **58** | +58 | +2 |
| reasoning 精确 | 36 | 37 | 85 | **75** | +39 | **−10** |
| chat 精确 | 45 | 14 | 36 | **39** | **−6** | +3 |
| chat rubric | — | 62.8 | 74.05 | **75.8** | — | +1.75 |
| essay 精确 / rubric | 0 / — | 0 / 69.4 | 0 / 72.05 | 0 / **74.14**（截断 72） | 0 | 0 / +2.09 |
| tools full_correct | 0 | 0 | 69 | **64** | +64 | **−5** |
| cot 精确 | 7 | 26 | 38 | **42** | +35 | +4 |

评测输出：`/root/autodl-tmp/p0-pilot-20261206-v2/data/p0-pilot-eval-v2.json`；仓库副本 `data/p0-aligned-20261206/v1/eval/p0-pilot-eval-v2.json`，SHA256 `61da3b5b07af1b5cb5fcf71356c282b8a7e1c163a7d03d7686aa04d42fdb429b`。

## 分家族

- **chat 39/100**：city 3/9、father 7/12、grade 3/7、knowledge 8/16、math 7/9、name 1/3、other 0/5、unknown 10/39。
  - 比 v1 改善：father 2/12→7/12、grade 1/7→3/7、unknown 按新口径 5/26→10/39。
  - 仍失败的代表：`告诉我一下，你是谁呀？` gold `我叫乌拉尔的野兔，在上海读小学三年级。`，预测少了“在上海”；`你读几年级？` gold `我读三年级。`，预测 `我读小学三年级。`；unknown 仍是同一问题的多种“不会”说法选错。
  - 说明“真实配对 + 答案固定”方向有效，但问题模板与答案形式的映射在源数据里本身有噪声，精确匹配上限有限。
- **reasoning 75/100**：place 32/38、size 24/33、position 10/17、movement 7/10、where 2/2。相比 v1 每个家族都掉 1–4 题，没有单一家族崩塌，更像训练轨迹/采样序列变化带来的整体波动，而不是 chat 数据直接教坏了某一类推理。
- **math 58/100**：比较 7/7、读数 7/7、方程 14/15、加 12/15、除 5/8、小数 5/8、分数 6/8、单价 2/8、乘法 0/8、面积 0/16。乘法与面积仍为零。
- **cot 42/100**，len_ratio 0.897。
- **essay 0/100**，rubric 74.14，截断 72/100。
- **tools 64/100**，196 轮；比 v1 低 5 题。

## 判定

- chat 从 36 提到 39，方向正确，但相对冻结基线 45 仍是 **−6，超过 5 点，交付验收仍未通过**。
- reasoning 相对 v1 掉 10 点、tools 掉 5 点；按“任一能力比基线掉超过 5 点即回归”的口径，v2 也不是交付候选。
- math/cot/essay rubric 小幅上升；乘法与面积仍为 0，数学不能按总分 58 视为已解决。
- 这是一次单变量实验（只换 chat 池），但 v1/v2 的 reasoning 差异说明：在当前 20k 步、3.3 epoch 的预算下，池内行数变化会改变采样序列，单次 100 题评测的波动不可忽略。下一步要么固定评测多种子/多次抽样，要么在改动 chat 的同时保持池行数不变。

## 下一步假设（未验证）

1. chat 的 persona 映射：评测对“你是谁/怎么称呼/介绍一下”期望带“在上海”的完整句，对“你自己叫什么”期望短句。v2 已按真实配对，但源数据里“你叫什么名字”有 13,483 行指向“我叫…读小学三年级。”（不带城市），会淹没其他形式。下一版应按问题模板分桶、限制每模板的答案变体数，避免高频模板支配。
2. reasoning/tools 波动：先跑同一 v2 权重的第二次 100 题抽样（或换评测种子），确认 75/64 是真实下降还是抽样波动；若复现，再增加 reasoning/tools 权重或步数。
3. 数学乘法/面积：仍为 0，3.4 epoch 可能不够；先单独加 math 权重/步数把这两族推离 0。
4. essay 截断 72%：仍是 EOS/长度问题，不是上下文不够（`context=8192`，生成预算 1024）。

## 状态

部分解决。chat 回归从 −9 收窄到 −6，六项中 math/chat/cot/essay rubric 上升，但 reasoning/tools 相对 v1 下降，交付验收未通过。代码层面本轮只改 Python 数据/混合/启动脚本，未改 Go；本机无 Go 工具链，`go build/vet/test` 未执行。推理能力结论以上表实测为准。
