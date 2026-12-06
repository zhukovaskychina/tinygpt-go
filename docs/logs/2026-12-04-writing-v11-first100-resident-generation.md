# v11首100篇常驻生成与联合审查输入

日期：2026-12-04（原始运行时间，Asia/Shanghai）。

问题：继续补作文独立作品数量及高年级完整习作，同时防止问题与正文分开审核后互不对应；避免每个批次重新加载教师。

根因：整体课程数量/覆盖门尚未完成。源卡、生成EOS和数据存在均不能代替实际内容验收；本批尚无模型能力结论。

处理：essay_scale在CPU冻结100个卡/教师任务/自然问题。root全量核对100父ID、卡规范SHA、问题SHA、年级、源brief及输入六标记为0，实际抽读前5卡、2阅读卡及3自创游戏完整任务/问题。其余卡语义不冒称root全文独审。卡作者的近邻全文阅读与去重记录保留，不能直接证明独立作品。

- 输入 `data/balanced-writing-v1/body-batch-v11/601-700-frozen-v1/jobs.body.jsonl` SHA256 `2945c5ad74ede8f23495560cd12af852f0cb0217fce7f2f786b2c6ce9967cc06`；卡 `8479cbe13ef47f22aad6602f03354578e7d4cdd0f1dcf776f749f256dfeaa5a1`；自然问题 `d425732cda2a21a018d02904b7dad5782e64f066114bfa69b2c76d3f643bdc2e`。
- 年级1–6为10/13/17/20/20/20；genre 35记叙/19写人/17写景/13状物/11幻想/5应用文。包括15阅读反思、3自创游戏说明。游戏主桶不作为纯叙事或完整高年级作品已合格证明。
- root校验脚本 `out/balanced-course-training-20261203/verify_v11_first100_inputs.py` 已运行。此前一次python -c临时命令因PowerShell引号未通过语法解析，未改输入、未提交GPU任务；改为明确文件脚本后全量通过。
- 唯一请求 `0014_writing_v11_first100`：2026-12-04T03:58:18+08:00开始，04:00:42+08:00完成；100篇、25,143生成token、100 EOS。同一模型实例 `8d438529d44442548a2a6acf528da1f5-model1`，load_count=1。启动后30秒内实际读取worker日志，reused=True、ready elapsed=0.0s。
- 进度 `/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0014_writing_v11_first100/worker.log`；服务日志同基目录 `teacher-service-v5-omp1-control/service.stdout.log`。
- 本地归档 `out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing-v11-first100-completed-evidence-v1/`。raw SHA `15df133b428feae43272472ce3446cf9753e0655d87afc690c03f33633c09fbe`；meta `e142f64d7452e308c7699647733d9bd5984dfe99ac446a8a79fc6e394a47919a`；xz归档 `f22cf8af0fafb4cf5f5cc61dc3a1112fab7ccc22788dd377d546fc7751cc8600`。
- 实际正文按父ID与已冻自然问题合并，all100联合输入 SHA `9f085465ed5be3bc2cc6bdba9e30af037f14d813099111190e185ff64f8ef18a`，前50 `8f00f0a65c9d324c528a4d8ffa593f2c90f869e222cb44653e7f558a30d16a8f`，后50 `2cf5bb65e17c25eaec159b04312e4dd453d5b27170805f33dba70067be8e4521`，位于 `body-batch-v11/601-700-paired-review-input-v1/`。实际问答六任务标记0。
- 前50交comprehensive_trainer、后50由root阅读全文联合审；改稿不得由编辑者自批，全部仍候选。

状态：生成及身份配对已完成；内容审查未完成，未通过全局去重/拆分/最终编码/曝光门。无学生训练或部署，不适用学生steps/epoch，不改约20M档模型结构或配方。6000独立作品/3000高年级完整习作及旧1939校对仍是未完成门。

## root后50篇实际全文首审与局部版本
root实际阅读651–700全部最终问题、正文和源卡；原题文19A、28待局部编辑、3隔离（669体育具体诊断及保证未核，687多段分数/糖水类比混杂，694文具真实线索/回答/胜组规则多处自相矛盾）。不是所有卡偏离或一般省略都当错，也未强改人物不讨喜台词/魔法/文学通感。收据651-700-root-joint-independent-v1/reviews.actual50.joint.jsonl SHAd17bed9066258136827dac62d4a76e22cc7e702c5b63c50e5227c5c97e337b24。

28正文改稿651-700-root-editor28-v1/pairs.actual28.candidate.jsonl SHA1a348f0f51c2ce50165162bd68fbf8d756397f52d3c53b135c5518031175bbaf。每项有old/new/count/逐步SHA及全文diff；全部最终问题不变，段落原文保留并标派生单段。含漏闭引号、接力棒持有人、3张纸玩法载体、读后感想象与给定事实边界、服务点保管等，编辑不新增父文。已交comprehensive_trainer非编辑者完整独审，root不自批。100篇实际proposed_messages再全量扫描六标记分别0、held640命中0。前50实际全文由comprehensive完成，报告38原A/12改稿正在冻结；未把消息草报代替最终收据。

当前：生成完成；首轮100题文实际阅读完成，局部修订独审/合并待完成，global independence/split/Go编码/exposure仍false；无学生训练。复现root审查源及选定版本见各SHA，out/下freeze_v11_last50_root_review.py、edit_v11_root_last50.py均拒绝覆盖目录。

## root独审前50的12份编辑
comprehensive前50收据SHA2fd87950325f6752a348722092dbf7db35094975d35bd380a285d3c5787f4ab3、12编辑SHA463bcdc1dc6f8488d7536ef5625b5dec0e31b2da9d3434756a5d267285361b32。root实际阅读全文/卡/Q/全部连续ops并核SHA，10A/2局部随访，收据601-650-edits12-root-independent-v1/reviews.actual12.joint.jsonl SHA8ab307e1fdb721f7ee27cd7f0737b105a2a1f7e88769fabf01640fa8c946e47b。602明确每组共同记一种声音或颜色；646把可能不再上课保为条件性语句，不确定离开不写成已知。新root2候选601-650-root-followup2-v1/pairs.actual2.candidate.jsonl SHA45529193e17e58ec59dc040d7e2d176a4d26e205def03c7ce28113004bdab9b0，保此前转交未送达的修复，近版和原教师→当前diff分开，交非root审。问题不变、零新父、未最终训练就绪。

## 交叉审收尾与当前97父文合并
root28获得非编辑者完整题文批准，收据SHAd70ff7375f78b04e2faa557a9ad5efae786ee5592f1bc4b6344120df0569078d；602/646两个root随访也获独审2A，收据SHA0c4451e498000761587c9298a60457d72990f612571acdf7e09417857c7fb24c，前稿由其编辑者编写的部分仅引用root既有完整独审，未自批旧12。
root运行merge_v11_first100_reviewed97.py按完整源对象与准确正文/问题/派生SHA、收据行绑定合并：data/balanced-writing-v1/body-batch-v11/601-700-content-and-query-reviewed97-v1/pairs.actual97.content-and-query-reviewed.jsonl SHA1a931212af8f4600bfd9eb1a52d05fd514719da12d2611fd3b5683af5b0d2da4。57份原正文+40份显式局部编辑=97父，669/687/694仍隔离；年级1至6为10/13/17/20/18/19。原正文字符38017，问题未变，六标签0。不是新增40父或97已证明独立作品。内容/题文局部问题已处理，全局近重复/结构独立性/拆分/编码/曝光未过，training_ready=false，不开学生训练。
