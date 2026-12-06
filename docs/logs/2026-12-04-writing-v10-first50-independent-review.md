# 2026-12-04 v10 401–450 前 50 原稿独审及 13 局部候选

问题：教师真实生成 EOS 只能证明完成输出，需按实际新 v10 system、卡/job 与全文检查内容，尤其现实读者与故事角色边界。root 审后 50，本审不重叠。

输入 `data/balanced-writing-v1/body-batch-v10/401-500-full-review-input-v1/first50.full-review.input.jsonl` SHA256 `cac7a8e99c1f2e17551fe19e3f8b0ea1f0840cf7154b7972b782f97768005e44`。50 条实际 raw/job/正文 SHA、真实观察 EOS 和未达 cap 均先绑定，但未据此批准内容。实际三种 system 已读：普通虚构允许合理姓名；应用文只按给定身份日期；读后感须现实阅读框架。640 持出实体程序零命中，未读持出题正文。

实际逐篇原文、卡与 job 全文审结论：37 accept / 13 minor / 0 rewrite quarantine。13 为 402、404、405、409、415、425、428、429、434、441、442、444、449。

- 402 恢复弟弟忘钥匙、感谢照看弟弟，删除未给 2024 年；404 删除把阅读目标变成作者身份的五年级；405 删除未给的星期六，未断言某年 6 月 22 必不是周六。
- 409 按给定卡恢复老师端汤；415/434 ASCII 闭引号属于格式，434 末省略语可保留人物尚在念叨，不伪称长度 cap 或必须加道理。
- 425 把持相机又已轮到我拍妈妈特写的转换明确为我先看合照发现缺妈妈，再接相机给爸爸；428 明确垫移外公手边，由外公放稳杯，去不清位置的保暖因果。
- 429 正在端上桌冒泡的锅不再写当前摸着凉；删未核气孔吸水解释，保可见纹理；盖钮以妈妈隔布操作且“刚才”回叙区分，另修 ASCII 引号。不是声称所有陶锅不能吸水，也不添加食品认证新门。
- 441 原文明确杆秤却混写砝码在秤盘与指针读数，改为看摊主移秤砣、提杆平衡。已实际打开[永康市税务局钉秤工匠现场报道](https://zhejiang.chinatax.gov.cn/art/2021/6/16/art_17846_507181.html)，该页记述拨砣提杆操作（页面 9–13 行）。
- 442 藤蔓挂卷心菜改回源卡明确的藤沿支杆与嫩叶，不编新品种。[张家口市农业科学院等原始农艺研究](https://www.casb.org.cn/CN/10.11924/j.issn.1000-6850.casb2020-0332)的表 2（页面 101–113 行）记录结球甘蓝叶球、短缩茎等实测性状；不把叶球当挂藤果实。primary 证据引用另存目录内 fact-check-primary-references.json。
- 444 明确为刺猬冬眠时松鼠所见的雪，不是睡着前；炭笔涂满白改为勾积雪轮廓。449 明确带球和跳绳，再抱球去另一边，不再没带却递球/传球。

本分区实际读后感仅 426、427 两篇，并非整批 15 全由本审阅者读过。两篇均有翻页/故事里/重读/合书的现实阅读框架，有帮放水桶、挪两盆让通道的具体故事证据。427 “觉得自己和小鹿成了好朋友”按读者情感比喻读，不硬判现实读者无说明进入故事。普通童话魔法、文学比喻、常规取工具/交接/擀皮等省略不作封闭规则题；允许的姓名不套旧 v9 禁姓名合同。未新增医学、食品或行政岗位权限验收门。

输出目录 `data/balanced-writing-v1/body-batch-v10/401-450-comprehensive-independent-v1`：

- `reviews.actual50.jsonl` SHA256 `c0d89516d7affd26ba40c4cf960d1d1ca3a0ca0c4314619f711a37f4f52266d2`；summary `6daac8bc3e6483c0ba7a6273a56cb960a0bc07b92721bbd00bc4eca8d9c55750`；index `bc4a036b08215748368cd43dd86d69a5df21f7e57508b00b024d3a0184019b30`。
- `local-editor13-v1/bodies.actual13.candidate.jsonl` SHA256 `267dd822aa40a8b4d0c49783c860719b22d29a19fb62f4e06745fb6ad2019691`。每条完整原/新/job、source SHA、显式操作及 offset/前后 SHA、完整 char/unified diff。语义桥接明确标为编辑，不假称只是标点。13 份 `independent_approval=null`、`body_review_pass=false`，编辑者不自批。

复现为 `python scripts/review_writing_v10_401450.py`（首次准备）、`python scripts/review_writing_v10_401450_notes.py`、`python scripts/edit_writing_v10_401450_candidates.py`、`python scripts/finalize_writing_v10_401450_review.py`，均拒绝覆盖产物。50 全覆盖唯一、11 rubric、逐字证据 offset、13 完整操作 SHA 链与两种 diff 重建、原/改实际六 TASK_LABELS 零均验证；四份脚本 py_compile 通过。仅 CPU，无 GPU/模型/学生测试，未改训练或 Go 推理路径。

状态：原审和显式局部候选完成，13 改稿待另一作者独立全文审。0 新父，未虚补尚未读的最终学生 query；query/Go 编码/全局近重复/split/预算/学生停止等门未由本记录通过，`training_ready=false`、`deployment=false`。AI 代理审稿不是专家认证或学生能力分数。
