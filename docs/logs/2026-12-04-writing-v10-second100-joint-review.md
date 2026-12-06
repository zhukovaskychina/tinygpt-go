# v10第二100篇：常驻教师生成与题文联合校对

日期：2026-12-04（原始运行时间，Asia/Shanghai）。

问题：作文数量不足；仅生成成功、EOS正常、源卡存在，均不能证明最终自然问题与正文匹配。需要继续扩充并在同一次审查中核对题目、正文、源卡及格式。

根因：原稿存在局部状态矛盾、假托原文的确切引语、问题要求未落实等内容问题。此处不以源卡每个未使用细节自动判整篇失败，也不把原创梗概的读后感范例冒称为真实原文阅读理解验收。

## 生成证据

- 请求 `0013_writing_v10_second100`，2026-12-04T03:22:09+08:00 开始，03:24:33+08:00 完成；100篇、25,376生成token、100 EOS，生成约143.6秒。
- 复用常驻v5进程 PID568546，同一模型实例 `8d438529d44442548a2a6acf528da1f5-model1`，load_count=1。请求开始实际日志显示复用、teacher_model_ready elapsed=0.0s。没有跨批重新加载教师。
- GPU日志 `/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-service-v5-omp1-control/service.stdout.log`。本地原始证据 `out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing-v10-second100-completed-evidence-v1/`。
- jobs SHA256 `9b98b805839b351148240338208b3016aed1d621e4aba57d2109f6ad4ea88894`；raw `cb95fd8ab6466229a1a00003cf9fef3212cb4f31dc7913a7d3a6ea4d0c18bb03`；meta `ea7d866c0de7fe7b6de9d7371140bb04048c8ca171fa68198ce3fc5664223f83`；归档 `660d2a66de7e8b13f7987621241f012320294e155ee3962c0ad3f9cfcfd651cf`。
- 自然问题版本v2 SHA256 `f0b3d9bc93f1c673c6230318c0bbc1035ab72ec25aab8e76068da0f90467d801`；按父文ID绑定实际正文，不按行号假配对。
- 100题文联合输入 `data/balanced-writing-v1/body-batch-v10/501-600-paired-review-input-v1/all100.paired-review.input.jsonl`，SHA256 `d2bd1daf5d2edb697a1fc24271297e2f98eb5fb28a831fd6fb7c9e231e603016`。实际问答六任务标签计数0。原始段落保留，单段版明确标为派生，尚未等于Go编码/格式验收完成。

## 内容校对与处理

前50篇由 comprehensive_trainer 逐篇题文阅读，32篇原正文通过、18篇局部编辑。root随后实际全文阅读18份新正文、自然问题、源卡、全部编辑操作，逐个重放操作与SHA验证，18份题文均接受为候选。

- 原50收据 SHA256 `38b8e7b7a75c595a9c5a6001106263ec6835ac25ac96d58cceaf4e81cf7622ed`。
- 18编辑候选 SHA256 `a8b3d125a6bb86b4c5692820051f8978ddad894997caca53bffbe9d402579371`。
- root独立18收据 `501-550-edits18-root-independent-v1/reviews.actual18.joint.jsonl`，SHA256 `b310dd27fce69d13dee2206e6b97c679ab0083ebe0ded8934a186f880c9bf805`。没有把普通动作省略、幻想和未知场地条件强行判错。

后50篇root已逐篇实际全文阅读，23篇原题文接受、24篇正文局部编辑、597仅问题编辑、562/567隔离。562跨段混淆故事父女与读者家庭；567基础字形与讲解设备过程混写，未凭一个词修正即通过。

- 原50联合收据 `551-600-root-joint-independent-v1/reviews.actual50.joint.jsonl` SHA256 `b6333c3d934f75719a4251db9c32a7fb7af534fc76fcb09d57f9de51dd5db685`。
- 新24正文候选 `551-600-root-editor24-v1/pairs.actual24.candidate.jsonl` SHA256 `43bb1260980bfcdc605ddccc008dbb106aa3478f28519ffcea938b9ecf8c25f7`。
- 597问题候选同目录 `query597.actual1.candidate.jsonl` SHA256 `bd5f38c23983c10bd14c8451440a2622c14a360b1a10fa03326a076143050b33`。
- 593、595将未提供的逐字引语改为读者想象；596补问题要求的熟悉盆土气味，并保留少年本来照顾薄荷的事实；599修新旧钢笔状态；600用给定的分种/播种作为依据，发芽只作未来想象。均为显式编辑版本，不伪装教师原稿，不增加新父文数量。
- 24正文及1问题已交给非编辑者独立复核，root不自批。

复现：`python out/balanced-course-training-20261203/verify_v10_comp18_root_review.py`（该脚本严格新建收据目录，已运行；再次复核请用新目录，勿覆盖冻结收据）。生成与联合输入构造脚本为同目录 `submit_resident_teacher_v5.py`、`collect_teacher_result.py`、`join_teacher_bodies_student_questions.py`，输入/参数见归档和manifest。

状态：部分解决。100篇已完成首轮实际题文内容阅读，42份正文局部编辑（18已独审通过、24待独审）、1份仅问题编辑待独审、2篇隔离。未进行全局独立作品/拆分泄漏/最终编码与曝光验收，所有文件 training_ready=false、deployment=false。尚未满足6000篇合格独立作品及3000篇高年级完整习作；旧1939篇未全部校对；未启动20M学生训练，也未作任何模型能力通过声明。继续沿固定综合能力配比，不改变为数学/推理专项。

## 交叉复核完成与98份当前题文版本合并
comprehensive_trainer实际读完root24正文编辑与597仅问题编辑并全部接受。24收据SHA4b84e0a079ae0f20d562dca6b8f726e4c1f996dbd0c22967c0147e81b8da8ec9；597收据SHA893e15b1ff494c83885244f6133c2730465eb881e72f416150e0fdbc1048be7c。root运行out/balanced-course-training-20261203/merge_v10_second100_reviewed98.py，校验各批收据完整候选相等、源输入深相等、父ID/问题/原文/派生文本SHA并合并当前98份。data/balanced-writing-v1/body-batch-v10/501-600-content-and-query-reviewed98-v1/pairs.actual98.content-and-query-reviewed.jsonl SHA07f1e9efb098747c4e6457b8eb8bd9258a60a2010a1da0c9be8978360ffc7003。56份教师原正文（含597新题）、42份显式局部编辑正文；仍只有98个父文，不把编辑版当新作品。原正文字符38,465；年级1至6为10/14/16/19/20/19。六种任务标签在实际问答文本为0。562/567隔离。此次内容/自然题文局部问题已处理；全局独立作品、去重拆分、Go编码/停止、课程曝光门仍未通过，training_ready=false、deployment=false，无学生训练。
