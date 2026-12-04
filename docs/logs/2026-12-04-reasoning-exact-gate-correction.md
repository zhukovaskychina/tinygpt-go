# 推理exact不能代替内容和整组验收

日期：2026-12-04。

问题：六能力汇总里cot已经把旧exact视作诊断，但reasoning仍可能把逐字匹配直接写入gate_score。参考答案或推导有错时，复制错误参考也可能获准；旧100题没有可凭空补齐的三态场景组。

根因：reasoning未纳入与cot相同的内容复核待定分支，缺少答案位CE和真实同场景整组门的明确阻断。

处理：scripts/eval_units_contract.py对reasoning保留legacy_diagnostic_score，将gate_score置null并明示前提/推导/结论内容复核、答案位条件CE和同场景整组仍需补证。没有捏造三态组、没有把待定视作0分或通过，没有运行新学生推理或训练。新增实际错误参考与完全相同生成答案的回归用例，断言exact100仍不得批准。

证据：先确认旧逻辑失败，再修改；本次重新运行 python -B -m unittest discover -s scripts -p test_eval_units_contract.py，15项通过。源码SHA如下：

{
  "scripts\\eval_units_contract.py": "d495ed6af260ce5160ac5d947b87617ed3254aa4a6aa3f53734d296b212beac3",
  "scripts\\test_eval_units_contract.py": "130f4cc758e4e9cf0fef8c8cf6d9b44985adb5771482bfec3a7a4ddcbc2097ab"
}

状态：错误批准路径已纠正；模型推理能力和正式语义/CE/整组验收仍未完成。代码测试通过不等于模型通过。Go路径未因本次评测汇总变更而改变。
