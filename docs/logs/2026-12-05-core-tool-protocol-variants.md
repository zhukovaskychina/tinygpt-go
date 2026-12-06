# 工具训练池结束语等长变体

日期 2026-12-05。离线准备于 09:59:01（UTC+08:00）完成。

问题。上阶段同一个候选在当前标准协议下单调用链为 53/100，旧协议措辞下为 0/100，多步面板为 0/100。此次定位到的输入限制是三个新工具池共 17,142 行全部使用同一条 `protocol.final`。旧对照还出现过措辞与数字宽度联合变化下的失败，固定结束语属于本次可单独控制的语料因素，模型弱迁移的其他原因仍待区分。上阶段结果见 [综合学习单位修正](2026-12-05-learning-unit-comprehensive-repair.md)。

处理。通过 `scripts/prepare_core_tool_protocol_variants.py` 读取冻结的 `elementary-learning-unit-repair-20261205-v1/package/manifest.training.json`，按行替换三个新工具池。结束语由原句和三种等义句组成，每种 19 个实际词表字符。以父行号与 ID 的 SHA256 排序，在祖先曝光符合和达到上限的集合内分别轮流分配变体。训练历史里的调用规则、环境、参数说明、工具注册表、自然用户请求、assistant 调用、工具返回、最终金标、行顺序、父场景、事实 ID 及原 `package_source` 均逐行比对。逐行 `augmentation_source` 记录父包路径、文件 SHA、行号、规范行 SHA、变体与代码 SHA。新增行、场景、事实和曝光均为 0。旧工具回放继续引用原包，三个新工具池继续沿用既有来源权重、行系数和祖先曝光。

| 工具池 | 行数 | 符合累计上限 | 原句 | 变体 1 | 变体 2 | 变体 3 | 最长实际输入 token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tools.new | 8,630 | 7,083 | 1,771 | 1,771 | 1,771 | 1,770 | 1,801 |
| tools.numeric.supplement | 8,000 | 8,000 | 2,000 | 2,000 | 2,000 | 2,000 | 1,356 |
| tools.long.new | 512 | 512 | 128 | 128 | 128 | 128 | 8,184 |

表内各变体计数以祖先账本中可访问的行计算。已到上限的 1,547 行仍保留在原位置，不进入新增访问。三池分别保留 0.06、0.03、0.01 的原来源权重，按原索引继承全部曝光与行系数。

证据。17,142 行均执行 Go 对话载体至 wire 的无损往返，使用冻结实际学生编码器和原始 persona 对父行与替代行逐行对照。输入 token 共 24,173,318，监督 token 共 1,672,565，停止位置共 54,802。所有行的输入长度、assistant 监督 token、监督掩码、答案位置、关键位置和 EOS 相同。六种任务标签与 OOV 均为 0，三个新池之间无重复 ID 或重复完整模型对话。落盘后按文件和父行逐条反查 SHA、顺序、变体、实际合格计数和目标文本哈希，结果一致。

离线逐调用复核覆盖 18,344 次记录。9,653 次算术调用由冻结参数重算，核对了 720 条确定的算术中间结果引用。7,717 条 MCP 夹具对话复用对应的读取、发现和独立会话原验证器，从原冻结世界重放 8,470 次调用。其余 221 次为冻结模拟价格服务失败，检查了错误结构、调用衔接及与父轨迹一致性。这些结果是离线来源校验，学生实际调用成绩仍以同权重闭环评测为准。

复现命令使用新的空输出目录。此次固定目录再次执行已验证会拒绝覆盖。

```powershell
python -B -X utf8 scripts/prepare_core_tool_protocol_variants.py --out out/elementary-core-tool-protocol-variants-20261205-reproduction
python -B -X utf8 -m unittest discover -s scripts -p test_core_tool_protocol_variants.py -v
```

边界与回归测试共 56 项，50 通过、6 项依赖本地 Torch 或冻结私有测试环境而跳过。调用参数、返回值、工具注册表、用户问题、最终答复、角色适配、祖先行号和键值、OOV 及标签污染均有拒绝反例。使用本机 Go 1.27.2 执行 `go build ./...`、`go vet ./...`、`go test ./...` 均通过。

原始输出与机器清单位于 `out/elementary-core-tool-protocol-variants-20261205-v1/implementation-report.json`，报告 SHA256 为 `a2058e3bff3c8c268464d9e10ec6d943f2d186a0c9d9c3b0a9f6a4b2714a9dd1`。父训练清单 SHA256 为 `de5410f2ff55c67371b737641eaa963a954e8c705a4be3a76b392e33fc4c7a00`。各父源、替代池、祖先曝光、行系数、词表、persona 及编码器依赖的 SHA256 见机器清单。

状态。三个工具池的离线格式与轨迹校验已完成，等待主任务整课准入及真实学生同权重工具评测。本次学生更新 0，未使用 GPU，`deployment=false`。

## 阶段二 · 模拟查价故障的请求和参数复核

独立复核在 `tools.new` 第 5 行（`g2-tools-00013`）发现验证器缺口。把请求中「练习本4号」对应的调用参数单独改为「课本」，同步重建角色载体并保留原错误结果后，旧验证器仍接受。旧检查仅比较了 `service_unavailable` 错误对象，未把这一结果绑定到冻结场景的用户请求、工具名称和商品参数。

新版复核按来源文档 ID 读取原教师造数据前冻结的 `inputs/tools.jsonl`。普通输入逐字核对原请求，长输入同时核对原注册表顺序所对应的固定后缀。原 `source/run.py::execute` 从冻结预期操作执行实际调用，检查操作队列已用尽，并严格比较错误结果的 JSON 类型。新增回归测试覆盖普通和长输入的错商品、长输入错请求、错误码改写，以及布尔值 `false` 被替换为数字 0。相关 Python 测试 58 项，52 通过、6 项跳过。

2026-12-05 10:05:58（UTC+08:00）完成对 v1 的只读逐行复核。17,142 行重新通过冻结编码器和角色适配检查，18,344 次工具结果全部重执行，其中普通查价故障 128 次、长上下文查价故障 93 次，实际冻结请求或调用错配为 0。原三个数据文件、原报告、父输入、祖先账本、行系数的 SHA256 均与 v1 相同。原生成模块及其测试已快照到 v1 的 `source/`，新校验器 SHA256 为 `724ff27332e91fa244d5a36a44c6b15f2c3cf1585d10ba5bb758dcd7b623453c`。

复核凭据位于 `out/elementary-core-tool-protocol-variants-20261205-v1/validation-v2/validation-receipt.json`，SHA256 为 `1729b257b309d790445c1776f1e599fd2024dc3599fa5b0a31aefe45fb7bb2f6`，分别记录原生成代码、新校验代码、成品、祖先账本、原夹具输入和执行器的 SHA。未重导出语料，学生更新仍为 0。

```powershell
python -B -X utf8 scripts/prepare_core_tool_protocol_variants.py --verify-existing out/elementary-core-tool-protocol-variants-20261205-v1/implementation-report.json --out out/elementary-core-tool-protocol-variants-20261205-v1/validation-v2-reproduction
```
