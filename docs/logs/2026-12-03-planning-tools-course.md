# 小学工具课程：指令跟随、自然目标规划与真实失败边界

日期：2026-12-03。

## 问题与根因

旧工具主要是固定格式单次加/乘调用，无法证明自然目标的1–3步规划、缺参追问、纠正后继续、真实失败和无需工具判断。Go目前只支持user/assistant，不能丢失独立tool角色，也不能把工具结果冒充普通聊天。

初版新课程的用户直接给了“先查单价、再算总价”等步骤，协调者实际抽读后指出：这能训练指令跟随，却不能当作模型已会自然目标规划。另初始失败/无工具边界只有24/8条，不能声称补齐。上述两点已作为独立缺口补课，但没有模型能力通过。

构建中一次检索目录碰撞：目标topic改为随机后，干扰记录仍按index取topic，偶尔和目标相同，唯一检索返回not_found，后续取book_id报KeyError。已改为从目标topic的下一个主题构造干扰项，并全量重算；初次不完整输出保存在`data/planning-tools-course-v1/failed-initial-build`，不进入任何manifest或选择配置。其他边界草稿因真实去重发现重复而隔离，正式引用仅下表目录；不使用glob。

## 固定 wire 与 Go 无损适配

通用接口为`scripts/build_planning_tools.py`的`adapt_wire(wire)`、`restore_wire(messages, adapter_map)`；独立恢复器在`scripts/validate_planning_tools.py`的`restore_adapter(row)`。

wire首system含实际schema上下文，user是自然问题。assistant调用为单行合法JSON `{call_id,name,arguments}`；独立tool消息保留`role=tool, tool_call_id, name, content`；最终assistant为自然中文。Go首user carrier精确保留`{schema_context:原system字符串,user_message:自然原文}`，tool carrier为`{tool_result:原tool.content字符串,tool_call_id,name}`；`metadata.adapter_map`记录原wire_role、原索引及carrier类型。可逐字段恢复所有wire内容，不把tool返回计入ordinary chat。

schema是紧凑声明`{name,description,parameters:{参数名:类型}}`，protocol明确所有键必填、禁止额外键；3–4个工具含干扰项，名称3变体、说明2变体、顺序变化。assistant调用/最终回复监督，schema和工具返回只是输入，调用后EOS与最终EOS仍由统一训练序列编码。没有实现demo或任何外部工具操作，预约/天气均明确离线模拟。

新目标课进一步变化参数名：乘法a/b、left/right、quantity/unit_price；减法a/b、budget/cost、minuend/subtrahend；加法a/b、first/second、left/right。独立oracle从实际说明里的运算和参数名确定语义，不依赖固定工具别名或left/right。

## 实物与边界

| 最终引用目录 | train/dev/sealed | 已验证范围 |
|---|---:|---|
| `data/planning-tools-course-v1/verified-v1` | 36000/1800/1800 | 14个受控指令工具族，0–3次调用，真实执行与无损适配 |
| `data/planning-tools-course-v1/goal-planning-v1` | 3000/300/300 | 8个无显式调用顺序的自然算术目标族 |
| `data/planning-tools-course-v1/boundary-v4` | 505/98/99 | train含180无需工具＋325失败/重试；全部702条去姓名/schema仍唯一 |
| `data/planning-tools-course-v1/selected-candidate-v1` | 7287候选训练行 | 显式配额选择，不自动正式入训 |

base 14族包括查库存、查单价、按主题年级检索、活动安排、检索后查询、查价再算总价、找零、检索/库存/预约、追问数量、纠正数量、服务失败、不必调用和库存不足。它是受控模板库存，不能声称39,600种开放规划任务。剔除仅schema变化/无关world ID造成的重复后，无需工具仅8/train、失败24/train，这些不足没有用stock比例掩盖。

goal每族375/train：买后剩余、单项总价、两类商品合计、另买物品后剩余、收到额外钱再支出、缺单价、纠正单价、缺数量。用户只提目标，不直接报先后调用步骤。第1条真实输入为“我是小朵。我有20元，买3本每本4元的本子，还剩多少钱？”，执行乘法3×4得到12，再减20−12得到8，最终“还剩8元。”。所有数字已给齐时没有查价工具/查价步骤；缺价格时先问用户，补齐后才算。纠正价格使用最新值。1/2/3步train分别375/1875/750。两项独立乘法允许交换求值顺序，加法/乘法允许等价交换操作数，不把单一参考顺序当唯一合理规划。

boundary train的180条来自不同的已核验模拟原始事实文段，每种18个文本目标各10条：摘书名/本数/单价/主题/年级/活动地点/活动/时间/编号，原句复述、加“请”、按语境回答、提取姓名、整理两字段、保留第二句、指定替换、选择指定句。原文、source_world hash、parent_source_document_id均保留。它们是有明确源证据的无需工具边界，不是新增180篇原创资料，也不是广泛自然聊天。

失败train 325条覆盖11个受控族：检索不到后换主题仍无结果、错编号后换号仍无结果、单价超时重试、预约无权限改变数量再试、算具超范围改参数再试、减法服务超时重试、不同周/星期无安排、天气服务不可用/超时/限流后重试、检索成功但单价失败不能计算、检索成功但库存失败不能预约、库存不足预约未办成。用户开头不提前泄露“服务失败请别猜”；不能把无结果编成成功。8个失败族有后续补充/更正/重试，链式失败会停止依赖操作。

去重先移除所有split人名，再对实际请求、语义轨迹、最终答复取hash，不计schema名称/顺序和无关world ID。重复直接排除，不fallback stock补数。train原330失败候选中5个检索重复排除，最终325；开发/封存也记录实际排除，因此不是凑足固定数字。boundary-v1/v2/v3为草稿/被替代目录，不进选择。

## 独立 oracle 与 mutation

验证器不导入对应builder的规划器/执行器。base/boundary从实际用户文字、实际schema说明、独立world fixture重建请求与结果；goal从真实可见全部user轮次提取数学条件、最新更正、缺参补充，再按实际schema参数名核验。family、oracle_trace、answer等metadata不作为答案真值。source_document_id/fact_id逐行绑定事实，split场景/名字池隔离；base/goal另核对640个全局禁止训练姓名命中0。没有运行模型、GPU或学生训练。

| 数据核验 | 选择/参数/衔接/执行结果/最终/严格停止/全链 |
|---|---|
| base | 39600/39600各项通过 |
| goal | 3600/3600各项通过；追问/最新纠正另列 |
| boundary | 702/702各项通过 |

这些是**金标轨迹正确性**，不是模型正确率/模型严格停止。

base mutation对各split前200行：wrong_args/wrong_result/early_stop/extra_after_final各579例全抓，wrong_chaining对≥2调用336例全抓。goal相同抽样：四类各600全抓，chaining525全抓。boundary全量：wrong_final/early_stop各702全抓，wrong_args/wrong_result/wrong_callid各452全抓（无调用文本任务不适用）。没有把不适用的无调用样本当“正确衔接”独立增分来证明规划。

## 配额、字符与曝光

`selection-inputs-v1.json`显式只列3个最终源，按14个base family取3782条、保留goal全部3000、boundary全部505，共7287。stock只取300，不让原8999库存行决定最终份额。旧1024工具使用另一种“调用：/结果：”协议，协调者另行迁移，本候选**未直接包含旧协议**。

选择器对全部7287行fresh oracle通过，完整messages重复0，user/assistant及wire所有位置六种任务标签计数0。每行仅出现1次；fact_id各出现1次，7133个parent source document出现1次、77个出现2次，底层来源重复显式报出，不冒充新事实。整体工具有效损失份额拟为4%，但选择器不实现训练或无限循环，最终配方仍由协调者冻结。

不能拿schema/carrier重复凑40M正文门：base train的adapter消息34,824,989字符中schema上下文17,718,157，剔除schema/tool carrier后的wire user+assistant为6,331,340；选定7287行adapter为7,399,301，wire user+assistant为1,401,666，schema为3,716,343。它们还包含JSON协议键，不等于这些字符各自对应独立知识。最长保守完整编码base1583、goal1369、boundary1361，未静默截断任何长文本。

## 命令与证据

```powershell
python scripts/build_planning_tools.py --out <新目录>
python scripts/validate_planning_tools.py --data data/planning-tools-course-v1/verified-v1 --out <新报告>
python scripts/build_goal_planning_tools.py --out <新目录>
python scripts/validate_goal_planning_tools.py --out <新报告>
python scripts/build_planning_tools_boundary.py --out <新目录>
python scripts/validate_planning_tools_boundary.py --out <新报告>
python scripts/select_planning_tool_curriculum.py --config data/planning-tools-course-v1/selection-inputs-v1.json --out <新目录>
python -m unittest discover -s scripts -p test_planning_tools.py -v
python -m unittest discover -s scripts -p test_goal_planning_tools.py -v
python -m unittest discover -s scripts -p test_planning_tools_boundary.py -v
```

10+6+5项测试通过，包含真实临时文件全流程、无损角色、源漂移、名称随机别名、跨Python hash seed确定性、自然20/3/4主例、缺价不得猜、最新修正、独立分支换序合法、18类源文本正确、11类真实失败、损坏源文不能用匹配答案绕过、失败后不得宣称成功/追加动作。未改训练/推理路径；Go全库检查由主任务统一执行。

| 文件 | SHA256 |
|---|---|
| base train | `7437d842f97eddd8cad441ad8dfe141e240369a057d2caef5d5a89408f8cc9a4` |
| base manifest | `13f98b544ea32ff36872bd95ab49db9dc40ac20327aab563032a49f2cb2d7a19` |
| goal train | `317e3f10d5cf362d08bec0d0488bdc2bd6811e06bfb01c07e72528b726203512` |
| goal manifest | `3a1650b851c7b4b9029188b28855a91361ca5c11a46f7089f850b33e06881908` |
| boundary-v4 train | `4d8212aa96df8a00ef7650980f8a01ef7ad4ce1f2782623840b70af8ca17d039` |
| boundary-v4 manifest | `3f4261ce63892a630b665c73ce9b16a00103b88cc683ff4308cf233624d63ad5` |
| selected train candidate | `1f91b0eceb3fcc5b1a8e446ed42a699efca36b842c182ccd2ac885b4c9276d87` |
| selection config | `d8a51f6b105ff21447963aa43d86cb7ed95b5b646a457784dc3b6efb8697184a` |

状态：本次受控数据/协议/独立oracle/配额候选已完成；开放规划、模型表现、最终全课程隔离与有限曝光、真实工具runtime/demo、六能力保持未验收。所有manifest仍training_ready=false，deployment=false；未训练，batch/steps/epoch/init/fast-kernel不适用，无新checkpoint。

## 阶段二：纠正来源 EOS-only 声明

协调者核对实际编码后确认：assistant监督目标是正文加换行，整段dialog结尾才追加EOS；Go decoder在换行处就停止当前回复。因此本课程原protocol.final“自然中文答复后EOS，不再调用”及metadata.expected_stop=EOS_after_final_assistant与实际回复边界合同不一致。它是数据声明错误，不能用模型“学会EOS”来解释。

新增`scripts/derive_tool_contract_v2.py`，输出`data/planning-tools-course-v1/tool-contract-v2`，不改上面任何冻结源：train8311＝选定7287＋trainer已转换的旧工具1024；`eval.opened-retention100.jsonl`另100，不混入train。

全部8411条仅修正首wire system JSON中protocol.final为“用自然中文答复并结束当前回复，不再调用”，metadata.expected_stop为`eos_or_newline_response_boundary`，并通过通用adapter重新生成首carrier/map；来源更正记录保留原final、原expected_stop、源完整row/file SHA、源行和原ID。ID保持原值，fact_id、source_document_id和原来源曝光字段逐字保留。独立比较wire[1:]、messages[1:]以及非允许字段，确保user原句、JSON调用、callid、tool角色、真实结果及最终答复均未变化。首system除这句protocol.final外也不能变。

fresh oracle与无损恢复8411条通过：base3782、goal3000、boundary505、legacy1124（含100 opened retention）。旧迁移工具另从实际问题/schema/参数/捕获fixture独立重算，天气/时钟仅是固定离线fixture，不声称当前天气或实时时钟。3项合同测试通过，故意改最终结果或其他事实/metadata均被拒绝。

8311训练行fact曝光直方图：8273个fact出现1次、16个出现2次、2个出现3次；这些来自旧工具本身的同一基本事实/不同语句，不因协议迁移冒充新事实。parent source document为8157个一次、77个两次。实际schema/停止修正规则与source-id映射均在新manifest和`source-id-mapping.jsonl`。

| v2输出 | SHA256 |
|---|---|
| train.jsonl | `4954dd2b0efbe001c966128e343f8e07054cd88ca3a7c9901992be2b42d00c78` |
| eval.opened-retention100.jsonl | `55ef7acab1d01cde9136c33990a196d3b213cf5f3250fd212ef2a2115d96ac2d` |
| source-id-mapping.jsonl | `b2c8b2c21f9a598caa9daeb6a0147b87c9cec21d9a33acf3f72ea05e57976f5f` |
| train.worlds.jsonl | `c8bde6a5f67c81c94ec7260cb3177a4f771adf3cadea7ae5b39a37a28c43bd26` |

复现：`python scripts/derive_tool_contract_v2.py --out <新目录>`；`python -m unittest discover -s scripts -p test_tool_contract_v2.py -v`。默认评测profile为eos-or-newline，observed eos/newline/length必须分开记录，newline不得冒称EOS。本阶段没有模型生成，observed_stop_counts=null；仍not-ready，不训练、不部署。
