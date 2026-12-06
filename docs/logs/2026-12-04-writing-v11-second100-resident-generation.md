# v11后100篇：输入范围修正、常驻生成及题文审查

日期：2026-12-04（原始运行时区Asia/Shanghai）。

问题：继续补小学作文；新版教师输入需与具体文种相符，不能把画图任务要求无条件拼进不需要图的游戏说明。

根因：卡作者冻结的701–800教师job在三个游戏说明中共用尾句“未给图样时先说明自创图上布局”。动作猜词0725、词语接话0742不需要图，可能诱导多余内容；画图合作0782才需明确布局。此为输入范围问题，尚未声称已观察到模型因此失败。

处理：v1原冻结保留。root新建`701-800-frozen-v2`，仅删除0725/0742两个prompt的上述尾句，0782保留；100卡、最终自然问题、system、metadata、T0、cap均与v1相同。原/新job规范SHA与完整prompt diff存`changed-jobs.actual2.jsonl` SHA`4bef3e68465f099deb640601e5103392ed08b2ce28cd2b4571233181948bd095`。没有重算未变卡邻居、没有改运行时路由或学生输入。

- v1 jobs SHA `3761ed478ddcf0ceaa4b0998f6dc7d166578b157cd86b9f753003378218e48b9`，原manifest `6fdeb40eefa8d03c351932638e279ef2b55da09c5005526b38fee86780e17e86`。
- 实际v2 jobs SHA `0f91b30c353f5206e936f6f85aa55f5caea2ccaf4df578da8b5b05e976e9c29c`；卡 `c38b5985ef6c5a312f57f56c731d60da3e19b4540825d073b3ae6716bc44449f`；自然问题 `4105f0c8d4e2d813253f6d81c6342a5a95c6516d2584c31c655d60d028fa98cc`。
- root全量核100卡/job/Q规范身份、年级/brief、六任务标记和held640零，抽读前5卡、2阅读卡和3游戏完整prompt/Q。变更后再运行既有`validate_teacher_job_contract`全部100通过。未冒称root把全部卡主题都独审。
- 本批1–6年级10/14/16/20/20/20，六文种35/19/17/13/11/5；含15基于原创梗概的阅读感受、5实际文书、3玩法说明。新阅读输入明确不是完整原文、不能假托未给词句及精确引语；普通文末允许具体动作/对话/发现。这些是本批准备改动，不作单变量模型效果结论。

## 实际生成与证据

- 唯一请求`0016_writing_v11_second100`，2026-12-04T04:36:18+08:00开始，04:38:42+08:00完成，100篇、25,532生成token、100 EOS，约144秒。
- 启动30秒内实际日志核reused=True、teacher_model_ready elapsed=0.0s，实例仍为`8d438529d44442548a2a6acf528da1f5-model1`、load_count=1。没有新模型加载/并发教师副本。
- GPU进度`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0016_writing_v11_second100/worker.log`。
- 本地`out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing-v11-second100-completed-evidence-v1/`：raw SHA `55e921d7a51af6793d77c7ebe33c1de118be18898ac4f844a16f7f0aee8f7bf7`，meta `3090c834ca7d9178c81a4dfd5ce231c83eda5ce126d4015554a47ff46548784f`，xz归档 `bcd92b94ec7b090af4275e681893024a4a0b9367353c0388671937224dacfaf0`。
- 按父ID与自然Q绑定后，`701-800-paired-review-input-v1/all100.paired-review.input.jsonl` SHA `03242a08881e34c69aea000410bd3494eefc9d3f5be3175084c87288336e7b07`；前50 `ad93e3a929ed2c3ffafe41e139d7bee81753da6e8cd685ccf84fd399845409c0`；后50 `15e3b5ad91f9acec907e1f72d32b8af66769fa4a619e1c5e2158f33f9b781650`，实际问答六标签0。

状态：生成/格式身份配对已完成，正文/题文内容审未完成。root接本100原稿完整题文阅读；如root编辑，再交非root复核，不自批。卡only200 registry引用v1是历史身份，当前生成实际引用v2，不静默覆盖。所有training_ready=false、deployment=false，6000作品/3000高年级及旧1939等门未全过，无学生训练，不适用学生steps/epoch。
