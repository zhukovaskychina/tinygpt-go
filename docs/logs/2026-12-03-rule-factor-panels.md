# 2026-12-03 规则评测分因子与结构外推面板

- 日期：2026-12-03，Asia/Shanghai。
- 问题：冻结规则开发集常把新数值事实与新问法同时改变，没有分别检测“训练事实换问法”“新事实熟问法”和真正超出训练运算/事实数的结构挑战。不能用混合变化分数把未学会的能力归因为某个单一因素。
- 根因：最初以train/dev/sealed文件为主要维度，尚未设计交叉控制的评测库存。
- 处理：新增 `scripts/build_rule_factor_panels.py`、`scripts/test_rule_factor_panels.py` 与 `data/rule-factor-panels-v1`。只读冻结 `data/rule-expansion-v1/inventory-v2`，没有修改训练源、角色、模型、vocab/context或正在合并的训练清单。
- 状态：五个离线评测面板及代码/独立文本oracle校验已完成；没有跑模型，没有训练，没有部署。模型准确率、整组三态、答案位CE、严格停止均未验收。

## 面板与实际数量

| 文件 | 行数 | 明确口径 |
|---|---:|---|
| math.seen-fact-new-wording.jsonl | 1,000 | 实际冻结train的算术事实，只换新问法，保留原答案及direct/trace要求；不是新算术泛化 |
| math.new-fact-familiar-wording.jsonl | 1,000 | 实际冻结opened-dev中筛选：数值事实不在train，实际操作树和问法骨架都在train；原messages完全保留 |
| math.ood-four-operand.jsonl | 1,000 | 四操作数、三运算并含括号；熟悉指令及2位数；显式OOD挑战 |
| reasoning.ood-five-six.familiar_train_names.jsonl | 1,002 | train实体池熟名，334个完整三态scene，5/6事实各501题 |
| reasoning.ood-five-six.novel_sealed_names.jsonl | 1,002 | 原sealed实体池生名，334个完整三态scene，5/6事实各501题 |

目标均达到，无数量缺口，共5,004条完整messages全局去重。两个逻辑面板各是/否/无法确定334题，所有query名字都在证据中，已知关系最短路径至少2跳。两个实体池各256名字且交集0；只用于评测，不能把生名面板纳入训练。面板已打开检查，因此“sealed”只指原池来源，不称新blind。

第一个面板覆盖11个符号运算家族；不包含全部应用题、比较和余数问法。第二个面板实际可筛来源主要是4种应用题、2种比较及余数7族；不能把它当所有算术操作的新事实面板。各族数量、direct/trace数、原来源ID/scene/file SHA均保留在manifest和逐行reference中。

四操作数挑战包含 `(a+b)×(c-d)`、`(a×b+c)÷d`、`a+(b×(c-d))`、`(a-b)×(c+d)` 四类，每类250题。Fraction精确答案，不用浮点舍入；含除法时允许精确分数。训练实际运算上限2；数值字面量`1/3`算一个数，不把分数内部斜线虚算成操作步骤。挑战使用原训练确实出现的外围提示语，操作树新于训练。

5/6事实逻辑分别有折向路径、分叉、断开分量、菱形延长等结构，正反说法和事实顺序变化。构建器用集合迭代求闭包生成标签，独立oracle重新解析实际文本，用BFS闭包核对；不是读取metadata中的标签来判对。

这些结构面板也有新数值事实/新图，因此定位为明确的结构外推挑战，不能说成随机实验已只改变结构一个因素；也不能以TV<0.05作为同分布通过门。没有把训练两事实捷径问题通过增加OOD面板掩盖，原细粒度资格更正仍有效。

## 代码与数据验收

测试先红：新增测试首次因模块不存在退出1，随后实现。六项测试现退出0，覆盖：

- 四数三运算精确结果及错答案拒绝；分数字面量与运算步数边界。
- 新问法仍按实际算式及每步过程判分；改实际算式而保留原答案会拒绝；假metadata答案不能影响oracle。
- 四种数学挑战多样本独立Fraction AST重算及输出变异拒绝。
- 5/6事实三态整组、query均在证据、known至少2hop，错误标签拒绝。
- 目标已存在即拒覆盖，并且在读取源文件前拒绝。

构建时实际扫描60万条冻结math.train文本，建立归一化事实集合、真实问法骨架和操作结构；没有仅信template_id或category。来源四个文件SHA均对冻结manifest逐一核对。第二面板只从满足实际骨架/操作结构均熟悉且事实未见的原dev记录筛选。

构建后重新加载全部5,004行，独立重新解析实际消息和答案；另外按reference ID从原train/dev重读2,000个实际源行，确认：seen-fact面板事实/目标/scene均不变，问法确实变；new-fact面板messages与原dev完全相同。五个输出SHA与manifest一致，全部逻辑scene三态完整，无重复消息。

最长content分别104/90/49/94/94字符；内容UTF8字节数加100预留最大382，小于2048。没有载入目标checkpoint执行其实际tokenizer/persona；完整真实编码仍需评测执行时核对，不把字符上界说成已验证模型输入。

执行：

```powershell
python -m unittest discover -s scripts -p test_rule_factor_panels.py
python -u scripts/build_rule_factor_panels.py --out data/rule-factor-panels-v1
```

两命令退出0。冻结清单 `data/rule-factor-panels-v1/manifest.json`，SHA256 `4b04779461df6754b5486f305db21933dae87ed768f4febded8b50f237565fa1`；独立重载与原引用核对为同目录 `validation.json`。逐行保留id/capability/subject/category/scene/split/axis/pool/answer/messages/reference/metadata，`evaluation_only=true`、`training_allowed=false`；这些新面板不得作为后续训练补料。

训练参数、epoch、初始化、回放不适用：本轮没有训练。后续模型验收须分别报训练拟合、已见事实换问法、新事实熟问法、四数OOD、5/6事实熟名与生名、整组与CE/停止，不能用一个总分替代这些维度。
