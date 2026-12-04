# 用户状态历史控制集跨槽替换修复

日期：2026-12-03（Asia/Shanghai）。状态：**已解决（本次控制集缺陷）；模型能力未评估**。

## 问题

独立交叉审查 v4 时，发现 `history_controls` 全消息 `replace(old,new)` 会改变非目标人物或槽位。实际冻结样例：

- `us-dev-topic_return-9-12-0000001-swapped` 第六轮从“陆清月替我保管的东西只有跳绳。”变成“陆清月替我保管的东西只有画画。”，本应只改程云舒的偏好。
- `us-dev-update-4-8-0000058-swapped` 同样把方思齐保管的跳绳变成画画。
- `us-dev-third_preference-2-0000014-swapped` 将无关人物的位置游泳馆改为画画馆。

逐组对原实际自然用户消息解析事件后比较：4,800 组里 **235 组改了目标 actor+slot 之外的事件**。普通槽位域外的保管物 2 组、location 7 组、plan 4 组，后两者合计 11 组怪地点。另有 7 组偏好超出原课程声明列表，不把“看科学书”等域外活动一概称为语义错误。旧 validator 能独立解析句式，却未校验普通槽位类型，因此“保管画画”仍通过。原 v4 train/history 没有使用这个替换步骤，不应为修控制集重建 150k 训练场景。

## 根因

字符串子串不携带人物、槽位和事件边界。“跳绳”可同时是偏好活动与持有物，“游泳”又是“游泳馆”的一部分；全局替换同时改了多条证据。只把 metadata 跟着改，再用句式 parser 自证，无法发现这一语义破坏。

## 处理

仅新增 `scripts/repair_user_state_controls.py` 和 tests、`data/user-state-controlled-v1` 及本日志。没有修改原 state builder、validator、v4 冻结文件、训练数据、模型或服务。

修复器从 v4 dev 真实消息定位声明的值区间，按 target actor+slot+原末态值三条件判断，只改对应值区间，不替换整个字符串。查询先于泛化声明识别，避免把问句当作事实。保留原声明的说法与标点；同桌的显式指代和性别维持。仅对真正受影响的查询重算 assistant 回复，其余问答和确认原样保留。

新校验先使用冻结 v4 parser 从实际 user/assistant 文本重放，再比 metadata。普通 location/plan/preference/book/held_object 检查声明域；组间再对自然解析出的原始事件逐项比较，只有 target actor+slot 的原值可变，其余字典完整不变。把许可编辑区间遮蔽后，所有用户句法、问题、标点也必须逐字相同；无关 assistant 回复不许改变。removed 不得留下目标证据，最后查询必须未知；swapped 必须改变已知目标金标，且无关信息不变。所有完整编码及 assistant/newline/EOS mask 通过真实 `encode_row` 的 AST 提取验证，不导入 torch、不调用模型。冻结 oracle 只调整其内存中的仓库 ROOT 供编码检查定位，磁盘快照不改。

输出规模：

| 文件/分类 | 数量 | 口径 |
|---|---:|---|
| controls.jsonl | 14,400 行 | 4,800 组，三条件各 4,800；覆盖原有全部已知控制场景 |
| not-applicable.jsonl | 400 条 | withdrawal 原末态未知，不算三条件通过 |
| fixed-cases.jsonl | 6 行 | 姓名、宠物两个面板，各三条件，全部保持三轮 |

姓名固定面板保留用户原失败顺序：“我叫小明，我的小狗叫豆豆。你能记住吗？”→问狗名→问用户名。另一个面板先问用户名再问狗名，使宠物成为最终目标。removed 面板没有初始个人事实，其三问均未知；swapped 只改该面板目标槽，另一角色保持。固定病例是打开的开发参考，不冒充盲测或 rolling 模型实测。

## 测试与原始证据

修前先让新增接口委托旧冻结逻辑，三条回归均红，失败分别为：

```text
test_activity_jump_rope_does_not_rewrite_a_held_object: 原跳绳被改成画画
test_swimming_preference_does_not_change_swimming_pool_location: 原游泳馆被改成画画馆
test_other_actor_same_preference_is_untouched: 另一人的看故事书被改成踢足球
Ran 3 tests; FAILED (failures=3)
```

修后命令与 fresh 结果：

```powershell
python -m unittest discover -s scripts -p test_repair_user_state_controls.py
# Ran 11 tests; OK；exit 0。
python scripts/repair_user_state_controls.py
# 4800 known groups / 14400 rows；400 not_applicable；6 fixed rows；exit 0。
python scripts/repair_user_state_controls.py --validate-only --report data/user-state-controlled-v1/frozen-validation.json
# passed_reopened_serialized_full_control_validation；exit 0。
```

11 项测试覆盖原三缺陷、姓名与宠物同字子串/完全同名、新值域拒绝旧错控、metadata 与文本一同改动但仍违反目标边界、同桌代词性别与去证据未知、withdrawal 不计通过、swap 金标必须变化、固定三轮面板和输出拒覆盖。新值域测试明确先复现旧 parser 接受错误，再证明新校验拒绝，不能只看结构合法。

最终从磁盘重新打开并逐组读取 14,400 行，重新与原 dev 对齐，普通槽位值域、实际自然事件、metadata、无关消息不变、三条件依赖和编码 mask 全量通过。**235 组无关事件变动→0；2 组非法保管物和 11 组怪地点→0；普通槽位域外→0**。最长完整编码 489。这里只使用完整字符编码，尚未把结果称为某 checkpoint 的实际词表 OOV 通过。

原始基线缺陷 ID 与全部 235 个 scene ID 在 `data/user-state-controlled-v1/validation.json` 的 before 中；全量落盘验证在 `frozen-validation.json`。`manifest.json` 绑定输入和源码；额外运行时输入 SHA 在 `runtime-inputs.json`。

输入绑定 SHA256：

- v4 train：`0a3877ef7da445f0c74f2448f574d570cc4f3217798b58345e8a9d91ffb0e06a`
- v4 dev：`0e91d12864629388f9a685ae91b0c5eeb4c5f1ed8ae39adcc91d50d050e857e7`
- 旧 controlled-dev：`722031900ba582261599aff78174635a95b76461ddcdc7abafa649aa6c78bb8d`
- persona：`14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51`
- 实际 encode_row 所在 tools/torch_train.py：`9d97cdcd93ccc85e93c8d410e9d224ad4423752bea1dc468e7b74e4f7ec11158`

主要输出 SHA256：

- controls：`21cd17c284a29dc7c40b0c7d09a8b427077ea30040ca3db3f29410dcb1f41f17`
- not-applicable：`9a6232f1ae3dcdecfb8fe5dced312dfcedf9f85c4ab47b3ee68d00b686e0323e`
- fixed-cases：`04c07c301ebda9e40083f07916c340d9a5b96e0bbd28c9a582827d6831ca30e8`
- manifest：`599b53eaec4e8d580d55eca93657966ea24c1bd09461ff175a805b38203ef4c8`
- frozen-validation：`50a5624a00e90991ec2eaba4045058ad9ffecce1b81f4b4cc58d84e7e85e32fe`

## 状态与边界

本次控制替换缺陷已解决，未解决的普通自然聊天域、真实滚动模型输出、当前 checkpoint OOV、全科最终混合曝光仍由主任务另行验收。400 条 withdrawal 明确不适用当前“已知换已知”对照，没有靠复制 unknown 结果凑 pass。只读取 train 文件作 SHA，读取 dev/旧控集实际行；没有打开 sealed 具体题目。

未训练、未用 GPU、未部署、未提交；不存在本轮 batch/steps/epoch/init/checkpoint/训练完成时间或六能力矩阵可报告。`training_ready=false`。新增离线脚本检查通过与模型推理能力通过严格分开。
