# 2026-12-04 v16按新流程机械校验后蒸馏

日期：2026-12-04（Asia/Shanghai）。问题：用户明确不要继续审计，要求直接蒸馏补齐原6000来源作品/3000高年级完整declared scope数量。本次1601–1800两批准备不改全局essay20%等比例、teacher/worker或学生模型。

根因/流程决定：此前逐卡近邻与内容复核成为数量流水瓶颈；本次是用户选择停止内容审计，不宣称已证明教师语义错误消失。root新指令生效时首100及初检文件已生成，仅前20近邻全文读过；立即停止其余80阅读与内容替换，保原始100任务卡。初检文件不作数据门，也不伪称100已经审完。

处理：新freeze_mechanical_batch.py只检格式/字段/数量/grade×genre/ID/精确brief重复/输入对齐/双hash/6marker/held640，复用普通、梗概读感、direct文书三类既有system，plain_body/T0/三档cap不变。元数据说明teacher-generated/not independently audited，independent_content_audit_required=false，near audit不再required。源卡仍如实记AI任务卡，而非把尚未生成的正文叫已存在。

阶段一1601–1700：100原稿未作内容替换，G4/5/6=25/30/45，六类35/19/17/13/11/5、10梗概表达/5文书/0游戏介绍。旧2300卡只核实际ID及精确brief，零精确碰撞；不把它当语义独立证明。100持久化card/job/Q身份、双hash和输出文件SHA重算一致，输入文本6marker/held640所有位置0。cap135400仅上限。

冻结data/balanced-writing-v1/body-batch-v16/1601-1700-mechanical-frozen-v1/：jobs SHA f7164853eea07814701ad2d750c8706a9be620016266cfd88bf1ea1a4fc533e7；cards SHA4f1008e7241b2b804572a28ba5acc1f51ad7da1d308f53f32193fe5c6e51cb25；questions SHA96076ff1d5e766493ddf39bed83249ab672ecf88f08d496ab37eb7c99aab532a；manifest SHA838977c001908407aa05bb10cc0f9c0665e1bc8db1f9371f4c9f91cea19e8a5f。原TSV SHAcd3093ee8f5e195a6f6f9fe057e9cb4f08fdaa10ceb6cbf6c20c6f8b13a99d57保持。

证据命令：python data/balanced-writing-v1/body-batch-v16/freeze_mechanical_batch.py --source cards.1601-1700.authored.tsv --start 1601 --out 1601-1700-mechanical-frozen-v1（拒覆盖）。该命令不是语义审稿器，未产生内容质量批准。

阶段二1701–1800：后100直接按机械流水准备，未跑top2近邻或逐篇内容审查，未做人工内容替换。G4/5/6=25/30/45、六类35/19/17/13/11/5，10梗概表达/5文书/0游戏介绍；旧2400卡仅核实际源ID、精确brief零重复，不作语义判断。三类合同/T0/cap135400上限不变，6marker/held640全位置0。

后100冻结data/balanced-writing-v1/body-batch-v16/1701-1800-mechanical-frozen-v1/：jobs SHA54813b1396c4fe04e5dbbe0f3f2bbc8d588fa564050cf108f6bb18050fce5bca；cards SHA68003f837d5fc2edb763f5ebe27a49d9f8daa296032146558f933c155b7dee57；questions SHA0bec30bf291ed06ce9473871159bf7e9e84a1a42dca8ba06640d42b500e6b3e5；manifest SHAf2449dd7e7b9a7fa95bd859b98a0d160740ce00b68584e7724f1e1931d6ec8a6。

合并200卡：data/balanced-writing-v1/body-batch-v16/cards200-registry-v1/registry.actual200.jsonl。200持久化card/job/Q身份与双hash重新计算、8份冻结源文件SHA核过。合计G4/5/6=50/60/90、六类70/38/34/26/22/10，20梗概表达覆盖12关注、10文书、170其余，无规则介绍任务。registry明确mechanical_gate_only、independent_content_audit_required=false，body_approval_count/independent_completed_work_count=null；不把换名或换问题版本计为新父。

状态：两批200机械冻结和自然问题草稿完成已交root生成。actualbodySHA仍待实际raw、正文未经独立内容审计，无卡作者质量认证，GPU调用0/学生训练0/旧1939内容修改0。新流程停止内容审查，未改变已冻结历史批准，也不把机械通过写成语义能力达标。
