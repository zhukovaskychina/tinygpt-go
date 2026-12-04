# 六能力矩阵语义门接入

日期：2026-12-03。

问题：数学仍以字符串exact直接作gate；工具旧参考轨迹匹配和cot exact也可能掩盖真实执行/推导问题。

根因：独立数学离线判分器和真实工具闭环/内容复核已存在，但主六能力生成入口未将诊断分数与验收门区分。

处理：scripts/eval_units_contract.py 接入纯离线score_retention_math（不进入模型输入或运行服务），逐题保留原始观察和semantic_score。数学报数值、显式算式、完整单位与实际停止，全部可判且停止证据齐全时才给gate_score。缺单位单列；未知题式/回答解析待复核，不能伪记正确或统一记0。工具旧轨迹匹配及cot exact保留legacy_diagnostic_score，gate_score=null，必须补真实闭环与内容复核。chat/essay仍待内容门。新增数学oracle自身SHA进评测输入冻结。

证据：先新增回归测试证明旧exact会错误直接给20分（预期gate待复核），再接入后14项主入口回归+8项独立数学检查通过。回归覆盖等价不同措辞、漏单位、答案对但显式算式错、达到上限、歧义输出、未知题式、工具/cot exact不能批准。out/balanced-course-training-20261203/math-semantic-integration-v1/verification.json 记录源码SHA；命令：python -B -m unittest discover -s scripts -p test_eval_units_contract.py；python -B -m unittest discover -s scripts -p test_score_retention_math.py。

状态：代码接入已解决；本次没有模型推理或学生训练，真实基线/候选六能力结果尚待运行，不能称数学能力通过。纯Python评测改动未更改Go训练/推理内核，最近Go build/vet/test证据保留在自然入口合同日志。
