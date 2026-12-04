# 实际学生参数与完整语义行预算门

日期：2026-12-03。

问题：trainer旧门只看raw messages总字符>=40M，append词表/2048位置后学生超过20M时不保证2倍；工具schema/载体可膨胀raw，不得据此开训。

处理：新scripts/course_content_budget.py提供纯Python student_budget及ContentAudit，packer/trainer共享。参数仅用于本仓库learned-position、无linear bias、独立Token/Head的Go GPT：12LD²+4LD+2D+2VD+CD。旧D384/L9/V4161/C1024固定groundtruth19,528,704；新V6002/C2048为21,335,808，最低max(40M,2P)=42,671,616。拒缺Go配置的教师架构/ALiBi/计数不符，不读取教师参数。trainer以实际migrated init.cfg和weights长度计算，GPU启动后的Torch逐参计数再次对照；未改模型数学。packer新增必须student_init:{path,sha256}，与旧vocab全部ID一致，按实际append后词表与目标context投影，manifest student_budget由trainer与真实init复核。

正式门按root裁定‘唯一完整语义训练行’计数：canonical(role,content)完整semantic view去重，不含ID/category；wire user/assistant保留，system schema、tool结果、Go JSON转义/载体、persona/边界均排除。wire必须真实lossless适配到最终messages，伪造wire或缺wire的工具carrier拒收。schema/ID换包装不补预算。同文多QA和历史前缀复用不会被宣称全部去掉：exact-message唯一字符、原文每行最大字符仅诊断，绝非另立更苛刻门；另写content-reuse-ledger.json逐document/fact的选入任务数、输入/assistant监督内容字符。不是原文/事实近重复全部识别，更不是40M独立原创散文。

API：student_budget(cfg,actual_parameters=None)返回actual_student_parameters/minimum_semantic_content_characters；ContentAudit.add(row)/report()/ledger()；validate_formal_gate(manifest,gate_semantic_content_characters,cfg,actual_parameters=None)。plan-only写实际预算与诊断但不启动；verify-only在无Torch时保留skipped/numerical_verification_complete=false，不谎报全数值验证；gates_passed必须严格布尔True，满足预算亦不代表自动批准。包装永远gates_passed=false。旧冻结清单不改，需新输入/迁移后才可正式用。

证据：out/balanced-course-training-20261203/student-semantic-budget-tests-v1/report.json含6个代码/测试SHA及每套原始log。新helper3tests、packer3tests、trainer15tests（本机无Torch其中5项明确SKIP）、migration套均退出0；先RED证明helper不存在，再实现。用20k schema/result仅7语义字符、伪造wire拒绝、同语义不同schema/ID预算只算一次、不同问题同文仍按唯一行计且doc复用诊断、raw90M/semantic40M在21.335808M学生门拒绝、错8B实参数拒绝、严格gates布尔、实际plan/verify无Torch且不启动等实质场景。新的小Torch逐参数清点测试已写，但本地无Torch未执行，需root远端补；没有模型能力通过结论。Go build ./...与go vet ./...退出0；go test ./...结果由本轮后续阶段追加。

状态：实现和本地可用检查通过，Torch数值交叉待root。未GPU、未加载真实checkpoint推理、未开训、未部署、未覆盖冻结文件/教师代码。

验证补记：Go build/vet/test ./...本轮均退出0（Go SDK C:/Users/zx187/go/go1.27.2/bin/go.exe）；历史昂贵探针按默认SKIP，未进行模型推理或训练。


## root补验：CPU实际Torch数值

23:41:57+08:00远端student-semantic-numeric-v1冻结11文件按SHA验证后，CUDA_VISIBLE_DEVICES为空、OMP/MKL各2线程，运行test_course_content_budget/test_pack_balanced_course/test_migrate_course_checkpoint/test_train_comprehensive_course共24测试，外层无跳过、exit0。实际Torch参数清单与公式、独立手算CE和梯度、full与microbatch/padding梯度、完整更新边界停止/一致快照均通过。嵌套一个模拟无Torch的skip用来证明formal拒绝路径，不是跳过实际数值。证据out/balanced-course-training-20261203/student-semantic-numeric-v1/{source-sha256.json,tests.log,tests.meta.json}，远端同名目录。

这是极小测试fixture的一次CPU参数更新，不能记成20M学生训练或能力成绩。正式学生初始化迁移/实际词表参数量/成品预算与候选训练仍待语料质量门。正文预算根合同：完整语义(role,content)序列整行去重为AGENTS唯一行计数，schema/转义/工具返回不计；全局message独特字符和原文max复用仅诊断，不能临时追加为更苛刻硬门；作品/事实多次输入和监督曝光独立台账公开，不冒称所有原文字数均唯一。

远端数值补证（主任务运行，本代理只读核证）：out/balanced-course-training-20261203/student-semantic-numeric-v1/tests.meta.json记录CPU24tests于23:41:57+08:00完成、exit0；tests.log中真实Torch逐参/梯度/微批/完整更新停止均OK，source-sha256.json与最终代码一致。嵌套模拟缺Torch的1skip不是实际数值验证跳过。仍不是20M学生正式训练或能力通过。
