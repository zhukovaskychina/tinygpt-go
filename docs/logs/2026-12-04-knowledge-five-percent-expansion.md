# 2026-12-04 常识扩充（按用户新要求在新增目标20%停止）

日期：2026-12-04，Asia/Shanghai。用户明确选择“先到5%”，并要求加快。状态：扩充进行中，正式候选仍是机械修正版full-pass-v4，尚未把新增草稿并入。学生训练未启动、deployment=false。

## 输入、目标与边界

基线：`out/course-quality-repair-20261204-v1/full-pass-v4/export/manifest.json`，SHA256 `c4c93a7d5767a31615cc3d796a3e07b5badd0042412965d19b742d2b6e182320`。523,679行；总有效内容45,983,537字符，常识620,762字符（1.35%）。保留其他池不变，达到5%至少新增1,766,753字符；本次按1,800,000字符准备，4领域×6年级共24桶，每桶75,000字符，240个主题。有效字符按项目字符级内容预算，不是JSON字节，也不等于每行是独立新事实。

现有可用库存不足，科学和字词来源基本已被纳入。没有通过重复字词、复制训练行、读取封存题目或重新贴类别来凑比例。主题、场景、来源父组和事实认证状态显式保留；全局正式划分待主任务冻结。

## 处理与阶段问题

1. `out/knowledge-five-percent-20261204-v1/`：48条非thinking单题试验，机械48/48通过，内容抽查发现淋湿归因感冒、语文偏题等，未扩大，已停止；原文保存。
2. v2：简化问题、收紧领域。机械48/48通过，但仍有冷热传递方向错误、误判指代等。未扩大，已停止。
3. v3：原生thinking每请求8问答，严格字数约束导致长篇计数字数，24个请求都在2048token处截断，没有最终问答。已停止，不能从中截取伪造final，也没有拿原始思考填充学生语料。
4. v4（当前选定运行）：每请求4条问答、去掉字数计数约束、原生thinking核对事实；保留原始native生成token及EOS，学生仅使用完成的最终JSON问答。先24请求小批，再以大batch扩量。所有运行都在新目录，未覆盖原始库或主任务配置。

当前GPU目录：`/root/autodl-tmp/knowledge-five-percent-20261204-v4/`；进度`progress.json`、日志`run.log`，原始结果`outputs/raw-generations.jsonl`，候选与拒绝分别记录。2号GPU，端口32837，公钥连接；不记录密码。教师是已完整核验的Qwen/Qwen3.5-9B，模型清单SHA256 `45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113`。

## 加速根因与隔离处理

实际环境缺少fla及causal_conv1d，Transformers5.3.0的Gated DeltaNet路径使用PyTorch参考实现。官方代码也显示recurrent与chunk函数可分别使用FLA，不需要先更换权重或升级整个环境。参考：[Transformers Qwen3.5文档](https://github.com/huggingface/transformers/blob/main/docs/source/en/model_doc/qwen3_5.md)、[FLA源码配置](https://raw.githubusercontent.com/fla-org/flash-linear-attention/main/pyproject.toml)。

仅在`/root/autodl-tmp/knowledge-fast-kernels-20261204-v1/packages/`安装flash-linear-attention0.4.2、fla-core0.4.2、einops0.8.2，以当前任务进程PYTHONPATH启用；未向共享teacher env执行安装或升级Torch/Transformers。旧环境没有nvcc，因此没有耗时构建causal_conv1d。

实际import确认Transformers使用FLA recurrent函数；微型BF16数值对照参考实现：输出最大差0.0001220703125，state最大差0.0013179183006286621（门槛0.02），退出0。证据在GPU同目录`kernel_probe.py`、`kernel_probe.log`。这只是算子数值检查，不能替代全量内容质量或学生能力验证。吞吐提升倍数须等相同口径实测，暂不声称具体倍数。

## 代码与后续检查

当前本地目录`out/knowledge-five-percent-20261204-v4/`：source/build_jobs.py、source/knowledge_checks.py、source/worker.py；检查器4项CPU测试通过。冻结输入为input-manifest.json，作业、旧问题签名、640隔离名字均有SHA；GPU运行保存源代码SHA。

### 后续阶段：限制教师思考预算

v4首批24请求耗时139.8秒，约425.9生成token/s，较v3慢路径约105token/s改善；但22个请求仍把2048token用在思考阶段而截断，仅有7条最终问答，未扩量、已停止。不能把kernel优化等同为可用数据吞吐提升。

当前选定运行改为`out/knowledge-five-percent-20261204-v5/`与GPU同名目录，PID20413，启动于2026-12-04T16:41:30+08:00。使用256token思考预算与768token最终答复预算，4问答一批；参考[Qwen官方思考预算示例](https://github.com/QwenLM/Qwen3/blob/main/docs/source/getting_started/thinking_budget.md)的两阶段方法，移植到已验证Qwen3.5原生模板。

第一阶段真实生成单独保存在raw-thinking.jsonl；到预算后供应的控制文本/闭合边界显式记为supplied_controller_segment，而不是伪称模型生成。第二阶段raw_text和token ID保持原始；学生仅接收完整最终JSON里的question/answer，绝不把控制边界或教师思考作为CoT训练数据。协议及阶段来源写进输入清单与原始回执。v5检查器4项测试通过，仍需小批核对、全量扩充与实际训练读取检查后才能报完成。

finalize.py将核验原始结果和脚本SHA、再次执行机械检查、按合同转换并仅合并knowledge文件；其他池逐文件SHA保持原样。verify_reader.py对新knowledge池单独执行实际encoder，对未变池以完整SHA复用先前encoder证据，然后实际trainer --plan-only重新编码全量。复用前要求trainer、persona、旧manifest和loader views均未变化，避免重复重写1GB未变文件；真实训练预检仍全量执行。

finish_checks.py最后以实际训练读取器的去重语义内容预算判断5%是否真正达到，并重新计算词表及20M参考架构预算。在这些检查完成前，不报5%已经完成，也不打开训练门。新语料仍是教师生成、未全面独立语义认证；240主题不代表覆盖整个小学课程。

## 用户改变停止条件：仅做新增目标的20%

用户随后明确要求“达到新增目标的20%就停”。原180万新增字符目标因此改为约36万；不再追求5%。原full-target自动收集流程已停止，pipeline.meta.json标superseded，避免继续按旧目标操作。

GPU进度首次越过阈值时，停止控制器于2026-12-04T17:00:21.237774+08:00向已核验PID20413发送SIGTERM。当时已完成390,328字符；工作器在当前进行中的批次完成后于17:01:47结束，累计7,567条、426,356字符。GPU后查为0MiB、0%。多出的批次结果原样留档，不全部并入训练候选。

按生成顺序选择至36万字符的完整问答，正好保留6,385条、360,000字符。最终候选目录为`out/knowledge-20pct-stop-20261204-v1/export-v2/`：总行数530,064，常识行数23,890。常识有效内容620,762→980,762，总有效内容预核算45,983,537→46,343,537，占比预核算1.350%→2.116%。覆盖236个实际主题父组、4领域和6年级；中途停止后各年级行数不完全均衡，不能称完整小学课程。

新目录collected保存完整停止回执、原始思考/最终生成、候选/拒绝、完成时间戳；所有源结果SHA再次验证。只学生问答进入导出，真实思考和控制段都留在原始回执中。其他九池的文件SHA完全不变。首次导出因未复制forbidden-entities输入而在合并前失败，保留无manifest的export目录不用；补齐同SHA输入后，改用新export-v2目录成功，不覆盖失败产物。

实际knowledge encoder已检查23,890条；未变的506,174条以完整SHA复用前次独立encoder证据。实际trainer --plan-only正在对全部530,064条重新读取、编码并核算预算，结果随后补充。仍无学生训练或部署。

补充库存探索：下载了固定提交`8b55868c6168adf86c30e7ca0f782cca1c514297`的COIG-CQIA若干百科/wikiHow文件，只做可用性查看；看到医学、成人/专业题材及版权元信息不足，并未作为本次小学常识候选的来源，也没有拿其正文喂教师。探索快照位于v5/external-sources，source-manifest标not_admitted=true。

## 最终验证与状态

状态：按用户修改后的20%停止条件，生成停止、原始资料收集、约36万完整行选取和实际训练读取已完成。开放事实的全面语义认证及模型六能力不在本轮完成结论内；原5%目标因用户要求而取代。

实际trainer --plan-only退出0，全部530,064条重新编码通过。独立knowledge encoder为23,890条，其余506,174条按原始source/view/manifest、trainer、persona完整SHA复用先前独立encoder证据；未把复用误写为本轮单独重跑。最终新内容360,000字符，实际全局有效内容46,343,537，常识980,762，占比2.116286%。常识行数占比4.507%，总行数530,064。

实际最长输入仍为1,771；词表5,188字，旧ID全部保留。D384/L9/H12/context2048/含特殊符号词表5190参考架构参数20,712,192，内容门槛41,424,384，实际余量4,919,153。参考架构不等于已经选择或训练了学生初始化。

最终manifest SHA256：`bb94a406708c81cdef7f9895b48045c41cb99d0b8feba010d547c3da88ccb5b1`。

实际读取报告SHA256：`0f3bff42a5c5ba830e1ebb3097807b0b9e8431f574d10bc508fa078847aa2f6f`。

教师原始候选SHA256：`56b75d58659c04d5e8647c20ccf03dad842035fc30fdc26b815a417de418f504`。

交付说明见`out/knowledge-20pct-stop-20261204-v1/README.md`、`summary.json`和`samples.md`。停止控制与原始额外行保留说明见selection.json。没有继续追到5%，没有学生权重更新或部署，没有改主任务现有输入。
