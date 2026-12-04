# 2026-12-03 数学基础覆盖与自然问答诊断

日期：2026-12-03。

问题：用户反馈数学能力差；此前math 5/100混合了多位运算、分数小数、方程、几何、应用题，不能定位1+1/九九或无标签问答。

根因：已确认数据覆盖和验收存在缺口，模型错误的全部机制尚未定位。对现有150000条math内容审计，0..9加法实际覆盖85/100、非负减法52/55、1..9有序乘法45/81；简单基础运算仅253行，约0.17%。源多不等于基础齐全或曝光充分。抽取可严格解析的27751条独立重算均一致，其余122249条尚未验证，不能宣布全量正确或全量错误。旧百题金标重算100/100正确，但题目全部带【解题】，不能当无标签能力测量。

源还发现同问“请计算35除以2。”分别对应17余1与17.5，未规定格式；这是指令歧义，不能简单当作某个金标算错。综合构建阶段须隔离冲突并记录，不把首个答案默认为唯一标准。

处理：新增scripts/build_elementary_core_math.py与对应测试，离线完整枚举并用算术恒等式逐条核验：0..20有序加法441个，非负减法231个，0..9乘法100个，除数1..9且商0..9的整除90个，共862事实；每事实结果/简短说明两种自然问法，共1724行，不复制凑token。新增data/elementary-core-math-v1；该补充不覆盖进退位、多位算法、分数小数或应用题，仍需独立课程与验收。

证据：python -m unittest discover -s scripts -p test_build_elementary_core_math.py，3/3通过，涵盖固定金标、全九九计数、坏答案拒绝、自然问答与拒绝覆盖。数据生成命令python scripts/build_elementary_core_math.py；train.jsonl SHA256为9342bc458c7db502fa4f05ba6e8dedcfdafab8f42330a05bd9c87f1ad12b1540；eval.basic-memory.jsonl SHA256为f99bf51e3b2527de240c6ad751cffc882eb153803da5d0b64343886264edb1ee。后者862题是已学事实的新问法，明确只检验记忆/指令，不叫未见算术盲测。

来源审计原始路径：out/elementary-comprehensive-20261203/source-audit.final.json、source-audit.math-panel.final.json、source-audit.math-conflicts.json。早期解析器的误报已在source-audit.errata.json标为被替代；本结论只用final与独立冲突证据。

后续数学验收须分基础事实、进位/退位、多位运算、分数小数、读题列式、单位与应用题；训练题拟合、新数值、新问法分别记录。先定位算式/计算/说明/格式/停止的错误，再决定数据或训练干预。基础样本占比和实际曝光必须在综合manifest报告；全表出现并不保证学习充分。

交叉核验：另一代理从实际2586条训练/评测问题提取表达式，以独立operator运算重算并核对assistant结果、metadata与文件SHA，全部一致；确认评测问题文本零重叠但事实全部已见。没有发现本补充的算术金标错误。

研究参考：[Teaching Arithmetic to Small Transformers](https://arxiv.org/abs/2307.03381)研究了小Transformer上的算术格式和中间结果监督；其结果支持把表示与短步骤作为可对照变量，不能当作本模型已经成功或应无限增加trace长度的证据。

状态：覆盖补充与轻量代码检查已完成；数学能力问题部分定位，未解决。没有训练、没有新checkpoint、没有部署；epoch/batch/steps不适用，不能用代码测试通过宣称模型数学通过。
