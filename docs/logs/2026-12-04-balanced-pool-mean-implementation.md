# 固定能力权重与有限每池批量实现

日期：2026-12-04，Asia/Shanghai。问题：旧固定quota在作文与60万数学/推理库存间没有共同1–2遍步数，不能用声明比例掩盖实际采样和目标系数差异。

授权与方案：用户明确批准B，合同 docs/superpowers/specs/2026-12-04-balanced-loss-finite-exposure-amendment-approved.md；实施plan docs/superpowers/plans/2026-12-04-balanced-pool-mean-implementation.md。原定阅读20条已交其他owner，不在本改动中。

实现：scripts/train_comprehensive_course.py 与 pack_balanced_course.py 增加显式 fixed-pool-mean-v2 / balanced-course-package-v2。给定选入行n与显式S≤min(n)，每池b=ceil(n/S)、访问S*b、固定每行w/b；原row_objective的assistant+newline+最后EOS与显式答案aux凸组合不变。各池每次正好b条，任意微批用逐行系数累加，global clip一次、Adam一次。legacy-fixed-quota-v1保持默认200和原sum/full-batch归约。未选正式S，未开始学生训练/迁移。

来源回放：新输入每个source descriptor可显式给 replay_class=old/new/unknown；packager真实核文件SHA并记录source_registry、原canonical行SHA、行号。old是root冻结的legacy-origin，绝不等于init必已见过。不能从capability/replay_ratio推断。混合旧新需在选样时给分类明确的源artifact，本版不重建历史训练史；同source SHA冲突分类拒绝，unknown可计划但formal provenance拒绝。日志原replay_ratio只标declared未验证。实际逐行曝光uint8与池固定系数相乘可重建行累计目标系数；source table/index、source SHA汇总、doc/fact访问与累计系数、原始行份额/加权回放份额分别落盘。每池raw CE/aux/stop/tokens、实际凸组合CE/aux损失贡献、静态系数质量均分开，不声称是梯度比例。停止CE只诊断，额外stop loss明确为0。

恢复与停止：resume_supported=false，CLI --resume明确拒绝；--init只继承权重，重新Adam/RNG/队列，不宣称精确续训。保留最近完整checkpoint、完整更新边界提交、save-every、started/finished/stopped时区时间。正式max(40M,2*实际迁移参数)去重完整语义行预算和gates_passed严格bool门仍有效，packager永远不自行批准质量。

验证阶段：新增 scripts/test_balanced_pool_mean.py。先观察缺mode接口的失败，再实现调度、有限尾段/seed、source加权回放；实际pack→Corpus→plan检查不等池、source真实SHA、mode不匹配/unknown与伪续训门、质量未放行。n=1001/S=1000明确二遍999行，不称少量。本地无Torch：精确snapshot v2运行29项，21通过/8个Torch项目skip；不能据此宣称数值通过。初版bundle遗漏旧预算test-only build_planning_tools依赖，1error留在v1；v2仅补该依赖，源代码同SHA，本地无error。

新真实Torch CPU测试（待远端）：tinyGPT不等10池/不等答案长短/aux与非aux/真实编码newline+EOS/padding，用独立logsumexp+逐池mean计算参考，micro 1/3/7/full参数梯度比较，错误全局mean作负控；实际CPU Adam更新在optimizer后发停止请求，核完整更新权重、step、逐行/source/doc系数、最近checkpoint。它们是NOT_A_MODEL_EVAL的微型合成数值检查，非正式20M学生训练。

冻结证据：out/balanced-course-training-20261203/b-pool-mean-numeric-v2/snapshot.tar.xz SHA cf4f918bb2d4aaea24eb6715624f2eacbb895697a43c51577df6d2f221a6368f；同目录bundle.meta.json、snapshot/source-sha256.json及本地tests.log/meta含前后SHA、开始完成时间。trainer SHA cc0d3dbed754bf302d1e66948bddabee127a474ddece3987faf0780fe59b574c；packer SHA fcb852fdcd85c5570b452b157c965b8cb2ed7418f002067d576b7df3fece885e。固定CPU命令 CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 <现有env python> -B -u run_cpu_checks.py，不安装或变更环境。

Go build ./...、vet ./...、test ./... 均exit0（Go测试使用合法缓存，当前仅Python改动），go-checks.json记录命令。状态：软件接口和本地可执行合同已验证；新增真实Torch数值待root协调远端执行，不宣称正式课程/gates或学生能力通过。所有冻结数据/teacher/模型数学/生产权重保持原状，deployment=false。

## 用户流程覆盖：停止额外内容审计

root转述最新用户明确指令：停止人工/教师逐篇内容审计、交叉审稿、反复修订及额外内容抽样；既定蒸馏量只做机械准入，身份 teacher-distilled-not-independently-content-audited，数学/工具仍确定性oracle。旧1939格式保留；不扩大数量，不立即开训。B CPU数值验证继续，它验证训练实现而非语料内容。

只读检查trainer/packer发现没有review_pass、teacher语义审稿收据或逐篇独审依赖。gates_passed严格bool是独立冻结准入开关，不指定人工内容review；packager固定false避免打包自动开训。实际student预算、来源SHA、编码及有限队列保持。packer docstring里的“reviewed pools”为旧描述性文字，不形成代码硬门；v2已冻源不为改说明文字漂移，后续以用户新覆盖合同明确来源身份。本轮不再接内容审计，也不把历史v14等人工裁决当新机械准入的强制条件。

## 远端CPU实际验证（root执行结果）

root已实际执行固定snapshot v2，运行目录 /root/autodl-tmp/elementary-balanced-20261203-v1/b-pool-mean-numeric-20261204-0702-v2。started_at=2026-12-04T07:02:34.399360+08:00，finished_at=2026-12-04T07:02:39.084721+08:00；29 tests，0 failures、0 errors、0 skipped、success=true。Torch 2.12.1+cu130，但执行device=cpu、CUDA_VISIBLE_DEVICES空、OMP_NUM_THREADS=1；未安装或改环境。12源文件前后SHA与冻结bundle完全一致。测试进程PID611441已完成，原teacher PID568546继续存活，未启动学生训练。

这些数值结果验证新B实际tinyGPT目标/参数梯度、padding/aux/unequal pools与微批切分、真实Adam整更新停止/权重和曝光账本；不是语料质量认证或学生能力分数。root正在下载原始tests.log/meta/launch至本地 b-pool-mean-numeric-v2/remote-cpu-run-v1；待其落盘后另核本地原件SHA，不再重跑。软件代码无需因用户停止额外内容审计而修改，本snapshot冻结。

## 本地原始证据独立核验完成

下载原件已实际读取：b-pool-mean-numeric-v2/remote-cpu-run-v1/downloaded/tests.meta.json SHA 262b7d1f60764c05cff5598dee34bd2b7c6bff51f6f538b4570656b7ef1063d5；tests.log SHA 7b73dfd90375694ab655f8a536baf38c3ee66dcd2444d4910e2062a518b3b6c9。下载xz SHA 591a22b3b9e85734864da4fb564bea987132180151d552c1abea0125c7616e4e。

comprehensive_trainer实际读取并断言29/0error/0failure/0skip/success、CPU环境、12份before/after/snapshot/当前workspace SHA全相等；另写 independent-evidence-verification.json。日志中两个嵌套optional_numeric skip是原合同测试刻意模拟缺Torch并验证formal拒开，不是外层真实数值skip；其他status=failed是故意注入导入/设备/模型/优化器/迁移失败的回归证据。B真实Adam测试日志step=1 loss=3.904816并完整stopped；独立poolmean/aux/padding/微批梯度测试ok。总体Ran29/OK，外层meta zero skipped。

最终状态：已实现并通过新鲜真实Torch CPU数值与机械合同测试，代码与v2冻结包一致。旧配额模式、模型数学和监督编码未改；无resume承诺、正式S未选、课程机械门/实际40%来源回放配方待root最终冻结；未进行20M学生训练或部署，也不代表学生综合能力通过。后续只接用户允许的机械打包/确定性oracle，不再内容审计。
