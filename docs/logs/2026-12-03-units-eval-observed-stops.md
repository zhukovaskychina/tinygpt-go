# 作文截断汇总必须使用实际停止事件

## 日期与问题

2026-12-03，Asia/Shanghai。单位训练六能力评测中，essay legacy truncated=0，但实际stops显示首轮66/100、均衡轮67/100触及生成上限。若只读legacy字段，会误判没有截断。

## 根因

eval_units_contract.py复用旧score_essay(rows, finals)，未传字符limit；该helper只在limit非空时用文本长度启发式增加truncated，所以默认0。新评测器已记录真实生成停止，这些记录才是本次截断的直接证据。多轮停止事件数与对话行数也必须区分。

## 处理

先保留实际评测来源为out/units-contract-20m-20261203/reference/eval_units_contract.initial.py，SHA256=c655c4793d4eb488c5c9bc5b465c3274450879eb28d7f2db8d60bea724f8a003。

新增observed_stops：统计全部EOS/换行/length_cap事件，同时独立计数至少一个length_cap的对话行。当前评测器的essay truncated使用该实际行数，不再用未提供的字符上限猜测。模型计算、解码、内容评分、阈值不变。

新脚本SHA256=e5d08112594b6a8931dcbd37b6e1fa58b144e9d1560786bee60b84e511234ead。未覆盖两轮冻结summary/raw；仅新增essay-stop-correction.json给出基于原始停止的纠正。

## 证据与验证

新增test_stop_summary_counts_actual_events_and_dialogues_separately先因缺少helper失败，再实现通过。用一条EOS对话和一条上限+换行的多轮对话，独立验证3个生成事件只对应1条上限对话。

python -m unittest discover -s scripts -p 'test_*units_contract*.py'：32项，30通过，2因本地无torch跳过；数值检查另在GPU真实补测。

重新读取已保存300条作文全部停止：baseline=0/100，first=66/100，balanced=67/100；和原始事件计数一致。证据out/units-contract-20m-20261203/essay-stop-correction.json；源码及新测试见scripts/eval_units_contract.py、scripts/test_eval_units_contract.py。

## 状态

当前代码报告缺陷已解决；历史冻结输出保留并明确以真实stops为准。没有新增模型推理、训练或部署；不据此改变模型未验收结论。
