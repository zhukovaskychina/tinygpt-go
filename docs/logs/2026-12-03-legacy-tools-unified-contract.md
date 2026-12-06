# 旧工具1024训练与100保留场景的协议统一

日期：2026-12-03（Asia/Shanghai）。

## 问题

旧工具使用 `调用：{"name":...,"arguments":...}` 和user `结果：...`，而新规划课程使用schema context、call_id标准JSON、wire tool角色和lossless Go carrier。混用两套输出协议会让格式差异被误报成内容遗忘。根任务要求不改旧源，迁移旧1024训练及原六矩阵tools首100相同语义场景。

## 根因与实际范围

逐行检查而非猜测：`data/legacy-reviewed-course-v1/base-review-v2/oracle-ready.jsonl` 中恰1024条tools，旧add512、mul512；全部一调用四消息。没有天气、时间训练。

原 `D:/workspaces/GolandProjects/tinygpt-go/data/generalization-7m/v1/tools.generalization.jsonl` 前100为：add32、multiply31、get_weather23、get_time10、无调用4。96条四消息、4条两消息；天气含3个“城市不对”失败，时间有“现在是什么时间/现在几点”两问法。不能把其天气/时间操作误称旧1024覆盖。

## 处理

新建 `scripts/migrate_legacy_tool_course.py`、测试和新冻结目录 `data/legacy-tools-unified-v1/`，不改旧源/历史exact或任何封存数据。

- 复用 `build_planning_tools.adapt_wire/restore_wire`，与规划/目标任务相同的schema-user/tool-result carrier，恢复wire逐字段无损。
- mul语义统一为schema名multiply，参数保持a、b；规范call恰call_id/name/arguments，JSON排序紧凑，call_id=c1，result由wire tool角色携带且name/tool_call_id链接一致。最终自然中文回答保持旧原文。
- 每场景提供add/multiply/get_weather/get_time四个schema，含干扰工具并打乱顺序，参数严格必填且无多余键。不通过自然题型路由运行时求解；问题解析和oracle仅用于此离线迁移/校验。
- 离线真实整数执行a+b/a*b；同时从自然请求独立读取数字和运算，核对旧call/旧result/最终答复，不信旧metadata自证。
- 天气/时间明确固定captured fixture，真实执行本地registry；不调用真实天气网络或系统时钟，不把旧场景文本当实时事实。天气错误保留ok=false/error而非成功值，最终不猜天气。no-call保留原四条自然对话。
- 所有实际模型输入/输出均用严格六标签归零规则，旧原始messages完整保存在 `source-mapping.NOT_FOR_TRAINING.jsonl`，只能作历史exact诊断；正式只选train.jsonl，不能glob目录。
- 每行保留源path/完整源SHA/1-based line/物理行SHA及规范JSON行SHA，对应原始ID；相同算术事实跨问法/交换律归并共享fact_id。
- `eval.opened-retention100.jsonl` 与旧首100逐条同语义、同参数、同原最终回答；基线/候选均用此新协议比内容和调用，旧exact另报，不以协议变化称能力回归。全100明确opened retention，不称盲测。

## 证据

```powershell
python -m unittest discover -s scripts -p test_migrate_legacy_tool_course.py
python -m py_compile scripts/migrate_legacy_tool_course.py
python scripts/migrate_legacy_tool_course.py
```

3项测试通过：正确参数/实际算术执行、lossless角色恢复、请求/参数/结果/call_id/schema变异拒绝、天气失败与错误成功答复拒绝、完整1024+100迁移和拒绝覆盖。变异测试重建carrier，避免只因stale adapter而假称语义oracle拦截。

另对实际冻结1124行逐条验证源映射：自然请求仅去历史六label、参数完全相同、mul规范为multiply、最终答复与旧源逐字一致；全部文件SHA与manifest一致。

| 项目 | train | opened retention100 |
|---|---:|---:|
| 场景行 | 1024 | 100 |
| 独立完整语义case | 1024 | 100 |
| 交换律归并后的primitive事实 | 1004 | 100 |
| adapter消息内容字符 | 868974 | 84966 |
| 监督token（assistant正文/换行/EOS） | 77550 | 7489 |
| 含固定persona完整最长编码 | 905 | 915 |

训练与评测完整语义case交集0，交换律/工具alias归一primitive事实交集0。检查范围只限这1024和100；历史初始化/已训练其他源曝光未证明缺席，不能称全局新事实。根任务最终实际多源清单仍要统一检查。

| 产物 | SHA256 |
|---|---|
| 原oracle-ready.jsonl | 360a52061b4443ca9f21f2670ae14efa3e324e84633b8d6a32fd52ef7d630c5d |
| 原完整tools.generalization.jsonl | 1e0b99d635ca29566fbd1af6b3bd5bbc03e3dcec0d3084b5835a21d621bf1eac |
| 新train.jsonl | bbe1b2cb737b5b3622ccd075e417c5498c1f1f7c526d886b131f63b18dc1963d |
| 新eval.opened-retention100.jsonl | 10844c02e1cbdc4ea16251b2c3618eada21ca5e3c74d5cfc628b894632acf08f |
| 新source-mapping.NOT_FOR_TRAINING.jsonl | 7fe68de1e33b7b2f502ab04ed89c7e7fd155027209ecc3ee0cf0a1428e7448c2 |
| migration script | a236bf8d29595f4aeb59dd74b39e4e946fe1d8342eaface814efb600e664cd3b |

## 状态

协议迁移及已列范围内离线执行/源映射已解决，`training_ready=false`、`deployment=false`。最终整合和同协议基线/候选真实调用回环验收由根任务完成，数据正确不等于工具规划能力通过。本子任务没有训练/GPU操作/部署，没有修改原六矩阵或历史冻结源。
