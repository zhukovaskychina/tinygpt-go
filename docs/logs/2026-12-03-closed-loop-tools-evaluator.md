# 真实工具执行闭环评测实现

日期：2026-12-03（Asia/Shanghai）。

## 问题与根因

旧六能力评测在模型工具调用错误时仍喂gold工具结果，无法验证真实选择、参数或链式调用，可能虚高。新规划/目标/旧迁移工具统一schema与call_id后，需要一个独立闭环。此次仅实现代码、fake model与真实离线执行器测试，不加载任何真实checkpoint，不操作GPU。

## 处理

新增 `scripts/eval_planning_tools.py` 与测试。执行路径只包含声明schema绑定、模型原始输出、严格JSON/参数校验、本地工具执行、实际result carrier和下一次生成。family/oracle_trace/expected answer不替模型选择工具、补参数或回答问题；reference assistant/tool内容仅在episode结束后用于评分。

支持实际范围：verified8类operation(search/stock/price/reserve/multiply/subtract/schedule/weather)；goal的add/multiply/subtract可变schema参数名；boundary故障/重试/calculator_limit/无排期/库存不足；legacy的整数运算和captured天气/时间（缺夹具返回fixture_unavailable，不读真实网络/时钟）。真实模拟预约更新内部库存。只接受明确tools benchmark，不用calculator代替纯模型math验收。

后续user事件从已固定wire的user项独立编译，或由fixtures显式传入：只有content、after_assistant_texts、after_tool_results结构时钟，不匹配或注入gold assistant内容；事件在实际自然回复/实际工具返回发生后释放。缺信息之前抢调用记违规；缺参/未知工具不补救，episode失败。

每action记录完整实际prompt、prompt IDs与两个SHA、原始output/generated IDs、观察停止、actual call及actual结果；实际wire和用户事件、违例全部保留。出现六label即原样留raw并终止，不能清理后伪装正确。动作/调用数有上界，context不足/生成错误归为episode失败。

结束后分别报selection/arguments/linking/final_content/strict_stop/strict_reference_dialogue/full_chain。linking检查实际call-result ID配对和可确定的reference数值依赖一致性；它不是已证明模型因果使用历史。严格参考全链之外、最终答案精确匹配且停止安全的不同计划/中间措辞只标review候选，不自动给full_chain通过。自然最终答复目前仍是冻结参考exact；不同但可能正确的最终措辞需另行人工内容审查，不能将exact差异直接解释成知识遗忘。

## 停止合同的实质修订

源protocol/metadata有EOS-only声明，但实际编码每assistant正文后监督newline，只在整个dialog末尾添加EOS，当前decoder遇newline即停。根任务明确冻结实际评测默认 `eos-or-newline`，与Go服务相同；`--final-stop eos`仅诊断。eos/newline/length分别记录，不把newline改称EOS；源声明不一致在每场景stop_contract里保留、汇总，不能掩盖。extra call、跨行额外内容或生成cap不能计为严格全链通过。

接口：

```powershell
python scripts/eval_planning_tools.py --model CHECKPOINT --data SCENES.jsonl --worlds WORLDS.jsonl --persona PERSONA.json --out NEW_DIR --tools-dir tools --device cpu
```

--worlds可重复，按world_id映射source_document_id。legacy可用行内execution_fixtures，外部--fixtures格式JSONL `{id,execution_fixtures,user_events}`，user_events可省。goal纯算术无需外部world。默认max-actions16/max-calls10/tokens192，拒绝覆盖输出。

## 证据

```powershell
python -m unittest discover -s scripts -p test_eval_planning_tools.py
python -m py_compile scripts/eval_planning_tools.py
python scripts/eval_planning_tools.py --help
```

14项通过，无torch导入或checkpoint加载。测试涵盖51个已打开train类别代表（verified14/goal8/boundary29）与legacy100，仅用脚本化假模型输出测试真实executor/协议；这151例不是模型能力分数。

关键负例（本阶段历史定义，后文阶段二纠正 linking 命名）：模型乘法参数故意错误，真实返回16，而非gold12；下一轮carrier确为16，但模型下一调用仍使用gold12，arguments/linking/full_chain均失败，最终碰巧说8也不得通过。另有oracle_trace/family污染不影响执行、未喂gold assistant的用户澄清、故障重试、未知工具/缺参、标签输出、独立乘积顺序变化review、cap/extra/newline停止，以及纯模型math拒绝。

## 阶段二：实际返回值衔接与参考匹配分开

问题：旧 `linking` 混合参考 call_id、carrier 配对与实际值依赖，不足以精确说明首步参数错后模型是否忠实使用返回值。旧 `final_content` 实际也只是最终参考字串 exact，不能当内容语义正确率。

处理：当前冻结计分 profile 为 `tools-closedloop-v2-actual-result-binding`。结果的 metrics 使用 `reference_linking_exact`（参考 call_id 与可确认的参考依赖参数匹配）、`call_result_carrier_linkage`（真实 call/tool carrier 配对）、`actual_result_binding_correct`（bool/None）和 `strict_final_exact`。删去含糊旧字段名。full_chain 仍严格要求完整 reference dialogue、参数、选择、停止等；合法替代计划仍只给独立 review 候选。

`actual_result_binding` 单独保留每条 edge 的实际源结果、实际目标参数、reference 拓扑、已判定 edge 分母及歧义原因。仅事后判分可读 reference 拓扑；执行器和 prompt 完全不读。支持 search 的实际 book_id 跨 stock 后再传给 reserve、price→multiply、算术 value→后续加减、两 product→add；唯一匹配的独立根调用可在事后对齐其交换顺序。无法确定相等字面量的依赖槽或无法对齐的替代计划标 `unscorable_review`，不伪称已证明因果使用历史。

单步/无依赖场景为 `correct=null,status=not_applicable,edge_denominator=0`，CLI `metric_denominators` 只纳入 bool；另报 actual binding 的场景 status 和 edge 分母，不以查询成功默认拉高衔接分。

三条真实离线执行的 scripted 证据：

| 实际执行 | 后续参数 | actual_result_binding_correct | reference_linking_exact |
|---|---|---|---|
| 错误乘法4×4返回16 | 20−16 | true | false |
| 正确乘法3×4返回12 | 20−3 | false | false |
| 错误乘法4×4返回16 | 擅自用gold12算20−12 | false | true |

第三例参考参数一致只能让 reference 指标通过，不能掩盖实际返回值没有使用。三例 full_chain 均失败。自然正确同义最终答复的 exact 不匹配仍须后续语义审阅，不能直接说内容错误。

证据：`out/balanced-course-training-20261203/tool-actual-binding-v2/actual-flow-cases.jsonl` 保留全部 prompts、raw outputs、calls、真实 results、newline stops；verification.json 记录代码 SHA 与原始输入 SHA。旧720个离线时钟天气 scripted单步案例用新 scorer 事后重算，full_chain仍720/720、actual binding全为not_applicable、分母0；结果在同目录 `clock-weather720-rescored.jsonl`。它们始终为 `NOT_A_MODEL_EVAL`，没有真实模型推理或GPU。

本阶段测试：`python -m unittest discover -s scripts -p test_eval_planning_tools.py -v` 为19项通过；另 `test_clock_weather_retention.py` 6项通过。新增实际值传播三场景、search→stock/reserve、price→product、两product→sum、单步分母和重排的实质回归。代码 SHA256：`d21eaae4169444bf195d1deeba8fcc23f14c6678f53726d3d42548f8ea0c6dd6`；tests：`6fd93a764d0addb5577e0ced8716537eb47d1a3849cb3a05e8b272dabbe819f2`。状态：计分定义已纠正，模型是否有能力仍未评。

原始fake证据：`out/balanced-course-training-20261203/closed-loop-tools-implementation-v1/`。每份明确 `scripted_fake_NOT_A_MODEL_EVALUATION`，测试codepoint IDs不冒充checkpoint词表。summary记录torch_imported=false/real_checkpoint_loaded=false/gpu_used=false。

| 文件 | SHA256 |
|---|---|
| evaluator | 57804216b62e2d06f01d409ba5c2b5ef1d0e1d4ba09ae87e0364f4e367850942 |
| tests | 30284c34ee5c089d5e15c08ed27fb47f90cb9579d589e0781f48275777c7ee63 |
| 错参数实际闭环raw | 014632fde7de36e7f9b464ccf13fbd69fd12dd0598e382ee839edeb46f6ab109 |
| 模型标签raw | 355c67ba3c2d015d34fee5e3e8efe664071781ff7c0a215f28659164c526aa10 |

## 状态

闭环实现与上述边界检查已解决。尚无任何基线/候选真实模型工具能力结果，不能宣布工具/规划或小学能力通过。最终同场景冻结和真实学生评测由根任务另行授权执行；source_stop声明需派生新版本统一，未原地改旧源。
