# 旧自然对话长度过滤核查

日期：2026-12-03。

问题：综合课程普通对话不足，需要确认旧源是否因旧上下文/输出预算被过度截断筛除，避免把全部量都补成数学跟进或记忆模板。

根因/发现：只读核对主仓库data/belle-dialogue/v2/select.go与candidates/audit.json，旧规则每消息最多100字符、每对话正文300字符、只2–4轮。历史原831036行中378171因message_length被筛，不能由此推断它们都适龄/正确。旧候选实际2986train、373dev、373sourceholdout仅结构候选；原文件约990MB现在本地/已知历史工作树路径不存在。未读取373源留出内容，未改变历史任何数据。

处理/证据：固定上游revision dc32eb8955e10ae1cd4189a50a566ef8f8254a65，原SHA45cd6505d320e6ecb09801ffdb7103809c6ab41fed26e2d514d30469614ea2cc。HEAD成功200/990032546bytes。新下载data/course-expansion-sources-v1/belle-context-v3只写4MiB即因过慢停止任务专属进程，download.meta.json含stopped_at/实际字节；未获完整SHA，source.jsonl不存在，partial绝不进入课程。一次HTTPS镜像range测试30秒仅1210461bytes（206），原GPU机器到HF443也超时（0bytes）。独立原始日志为本轮exec输出，局部文件out/balanced-course-training-20261203/belle-mirror-range-test.part及GPU同实验目录belle-range-test.part；这些均未验证完整源。没有反复下载或绕过校验。

状态：部分定位，当前没有可用的新大对话源，未生成新候选、更未宣称被筛行可直接恢复；不阻断正在进行的作文/多轮真实生成与旧源审核。后续若获得完整固定源才按现2048合同另建候选过滤与语义门。没有模型训练/推理/生产或部署更改，deployment=false。


## 阶段二：官方分页artifact的可用路径（不同于原990MB文件）

root新鲜访问官方Dataset Viewer /parquet和/rows成功200，两者header x-revision精确dc32eb8955e10ae1cd4189a50a566ef8f8254a65，rows响应num_rows_total831036/partial=false/row_idx/truncated_cells齐全。官方文档https://huggingface.co/docs/dataset-viewer/en/rows明确支持offset与length<=100按页下载，不必下载整个数据集。原官方内容源版本一致，但HTTP JSON页是新的artifact，绝不宣称原990032546字节文件SHA45cd...已取得/通过；逐页body和header SHA另冻结。parquet为310940589+276085700字节的自动导出，未下载。filter学校一次请求20秒超时已单列out/.../belle-official-viewer-route-v1/error.json，不反复试。

在data/course-expansion-sources-v1/belle-viewer-snapshot-v1/download-plan.json预先冻结200页×100=20000原始行、seed20261203。只程序读取历史train/dev/source-holdout的source_row_zero_based和哈希，不打印/人工查看373封存正文，排除全部旧source所在3006整页再确定性选200页。comprehensive_trainer接手4并发、每页严格revision/顺序/全行/无截断核验、进度和全HTTP证据，只候选未语义批准；不得静默减低源冻结与小学/角色/无标签/名称隔离质量门。

另初查COIG-CQIA主发布页仍License More Information Needed（https://huggingface.co/datasets/m-a-p/COIG-CQIA/raw/main/README.md），未下载或选入，不能用ModelScope镜像Apache标签覆盖原来源事实。Belle generated_chat_0.4M官方说明是带角色介绍的剧本生成、同GPL研究限定（https://huggingface.co/datasets/BelleGroup/generated_chat_0.4M/blob/main/README.md），并非当前user/assistant历史；未下载/替代普通对话/冒充0.8M同文件。新分页路线用原0.8M真实结构，仍不保证这些行已适龄或正确。
