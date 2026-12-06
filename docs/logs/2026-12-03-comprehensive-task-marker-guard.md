# 综合训练最终编码的全位置任务标签守卫

日期：2026-12-03（Asia/Shanghai）。

## 问题

用户新增硬性要求：六个历史任务标签 `【对话】/【作文】/【解题】/【推理】/【工具】/【推导】` 在所有实际user/assistant训练文本和tokenizer输入中均为零，不只过滤首条user的开头；分类只能保留metadata。原encode_dialog只拒绝leading user标记，助手文本、内部引用和后续轮次任意位置仍可进入编码。

## 根因与复现

旧判据为 `expected=='user' and text.lstrip().startswith(TASK_LABELS)`，覆盖范围不足。新增回归在旧代码上失败：污染message的fixture进入tokenizer；带标签persona未被拒绝。没有实际训练来证明问题，也未修改已有冻结语料。

## 处理

仅修改 `scripts/train_comprehensive_course.py` 与其测试：

- 新增全子串检查，不再把“引用标签”豁免为自然内容。
- persona_prefix完成最终字符串后检查；encode_dialog在任何tokenizer字符查找前检查最终prefix和全部messages，包含assistant/第二user轮/内部引用/工具JSON中的标记。
- 实际每次向编码器append的文本再检查。非法输入立即ValueError，不边编码边静默删除正文，也不改变answer span偏移。
- metadata不输入编码器，允许记录历史分类字符串。未删除工具JSON协议、内部问答边界、换行或EOS。
- 保留TASK_LABELS常量供断言使用；不改历史normalize_messages语义、不覆盖旧冻结文件、不加runtime任务路由。

## 证据

```powershell
python -m unittest discover -s scripts -p test_train_comprehensive_course.py
python -m unittest discover -s scripts -p test_build_poetry_curriculum.py
python -m unittest discover -s scripts -p test_build_pinyin_curriculum.py
python -m py_compile scripts/train_comprehensive_course.py
```

训练器13项中9项通过、4项因本机无torch SKIP；诗文4项、拼音3项全部通过；py_compile通过。新增两项实质回归：六label逐一放入4条消息的引用位置及persona/prefix全部被拦，拒绝前零tokenizer查找；有效工具JSON、metadata含历史标签的多轮样本实际ids反解与预期完整文本逐字相同，正文无六label且问答/换行/EOS保持。

上阶段根任务远端14项测试全通过，证据 `trainer-numerical-tests-v3.log`；不能把该历史通过当作本阶段修改后的远端复验。本阶段尚待根任务重跑最新16项训练/迁移测试。

| 文件 | SHA256 |
|---|---|
| train_comprehensive_course.py | 30fd43fdee2eb295e66a952727f4bd8ea9cc3240a87a2534544cc688af64b9e4 |
| test_train_comprehensive_course.py | e688e73a04a9d66c6564c47000d334064a401dfc8d64e6fa3439b9296bd5e34a |

## 状态

已解决最终编码入口的标签守卫；根任务负责最终语料packer和评测新目录的同一合同整合。代码检查通过不代表语料内容/模型能力已验收。未训练、未GPU操作、未部署，未改变模型数学或任何封存评测。
