# 原保留集math100的独立有理数评分

日期：2026-12-03（Asia/Shanghai）。

## 问题与根因

原六矩阵math只做参考字符串exact，会把8405与“答案：8405”、119/50与2.38当作回归；也可能漏掉最终值正确但显式推导错误。根任务授权新离线评分器，不修改主六矩阵逻辑、不向模型提供求解器。

## 处理

新增 `scripts/score_retention_math.py` 与对应测试。题面独立完整regex覆盖当前100的14种语法：整数加法、乘法、除法、小数加法、分数加法、带指令x方程、裸x方程、矩形面积、平行四边形面积、书价总价、剩余页数、数比较、把两数相加改写、求两数之和改写。

derive_question只接收题面，不读取storedanswer或其他目标。所有运算均Fraction精确数，不做浮点容差猜测；未知题式抛UnsupportedQuestion。表达式为有界递归下降，只允许有理数、x（仅对应方程）、+/-/×/÷及括号，没有eval、外部工具或runtime题型路由。

预测接受明确闭合结果语法：单个整数/分数/有限小数、中文分之、答案/答/结果等明确包装、x=原子值、绑定的元/页单位、可逐项核算的等式链/比较。不能把重述的3323+5082当已算出答案；不能从“幸运数字是8405”之类文字提取末尾数。未知/多答案/含糊额外文字标unscorable_review，content=None待审，不硬判内容0。

逐项独立输出最终值、全部显式算式是否正确、单位绑定/缺失、严格参考exact、观测stop、substantive content及strict content。最终数正确但3×4=13等显式算式错误仍失败；中间或最终显式错误单位也不能被后面的正确答案遮盖。比较式必须绑定题目的两个数字，允许交换顺序后的等价大小式，1<2不能回答另一组数字。

## 单位与停止口径

旧金标书价8题/剩页7题全部省单位。数值正确性与必要单位完整性分开：省单位列missing_unit=true，unit_complete_correct=false，不把旧金标误称数值算错；错误显式单位直接content失败。调用者可按冻结门选择unit_complete字段，但不得把两个维度混为一谈。面积题没有给长度单位，不自动杜撰米/厘米；“平方单位”可作一般面积维度。

stop只读取真实observed.stop/tokens/effective_limit（eos/newline/length_cap等）；没有观测就保持strict_stop=None，不编造停止通过。实际cap为strict失败；停止证据缺失/自相矛盾标无法确定，不自动当模型算错。六label/empty是另列模型合同失败，不清洗输出掩盖。CLI不接受历史keep冒充当前通过。

## 接口

```python
derive_question(question)  # value是Fraction或比较关系；不读金标
score_prediction(question, prediction, gold_reference=None, observed=None)
audit_cases(path=DEFAULT_CASES, expected_rows=100)
```

score_prediction返回JSON可序列化dict；主要字段value_correct/equations_correct/unit_binding_correct/missing_unit/unit_complete_correct/content_correct/strict_reference_exact/strict_stop/strict_content_correct/status。gold_reference仅用于exact诊断，不作为数值oracle。

```powershell
python scripts/score_retention_math.py --cases FROZEN/math.generalization.jsonl --out NEW_AUDIT_DIR
python scripts/score_retention_math.py --cases FROZEN/math.generalization.jsonl --raw REAL_SIX_RAW.jsonl --out NEW_SCORE_DIR
```

raw模式核对同一预注册100题文件SHA、全部唯一index、原case完整消息一致和真实generation_raw，不改主eval脚本。不同源/fixture只作新版本audit，不自动继承“已打开原100”身份；输出保完整source/case SHA与已知范围。

## 证据

```powershell
python -m unittest discover -s scripts -p test_score_retention_math.py
python -m py_compile scripts/score_retention_math.py
python scripts/score_retention_math.py --out out/balanced-course-training-20261203/math-retention-oracle-v1
```

8项实质测试通过：实际100金标独立重算/14类、同义格式与有理数/有限小数等价、最后正确但显式计算错误、元/页及中间错误单位、比较方向/数字绑定、未知题式/预测不抓最后数、停止证据分离，以及合成错误gold只报告不改源。

实际源100结果：全部数值/已给算式正确，gold_issues=[]；15条省单位告警。没有发现需要新corrected数据版本的数值错误，未静默改任何冻结文件。原始audit位于 `out/balanced-course-training-20261203/math-retention-oracle-v1/gold-audit.json`。

| 项目 | SHA256 |
|---|---|
| 预注册math100源 | a508a93517937b362c49a001111e0093ad57329465a4382f88075defbe227060 |
| 100 case manifest | d5157d1b0185996af3d574cd8be741950e579f0b6af5c8c7c3668f32b2faa298 |
| scorer | d520b2f261e3b6a1b3495595a77734d06ae840965e169ca42024178ba41d9906 |

## 状态

离线评分实现及金标独立核算已解决；实际基线/候选模型math保留评分尚未运行，未加载checkpoint、未推理/训练或操作GPU。范围只是已打开历史保留集100题及14种明确语法，不是盲测、未见组合证明或小学数学全能力通过。该oracle绝不注册进学生服务或用作运行时题型求解器。
