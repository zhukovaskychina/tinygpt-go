# 首6应用文直接成文后的独立全文复审

日期：2026-12-04，Asia/Shanghai。

问题：原共用故事开头要求与应用文目标冲突，root实际跑了同6父的直接文书控制后，教师仍有题设称呼、班号、事实或日期偏离。此次不替教师自批，独立审root5份明确修文与0010原样直出。编辑版本与原稿同父，不把控制或修订当新作品。

输入：`data/balanced-writing-v1/body-batch-v9/practical6-root-editor-v1/edits.actual5.candidate.jsonl` SHA `4ea1fd7068919bb50b73351d3c12dcbe6cbf75cf2db82cc939a945c81099e904`；真实raw `out/balanced-course-training-20261203/teacher-service-v5-omp1-control/v9-practical6-completed-evidence-v1/0006_v9_practical6_direct.raw.jsonl` SHA `aace92a2ac5d2a3e1d39ce9b5d552bcfdf9b3825c5b977158f2dada8a5db1502`；实际jobs SHA `e1e4bfe1102b75a2e80edaabf8e851ff57ce4bc529ac8c8a0a2c470ebb58f0c2`。本代理逐篇读完整source_job、源brief、教师原文、当前修文及完整字符diff。身份独立于root正文编辑者与教师的AI，曾编源卡，非盲审、人类或专家。

结论：当前6份正文全accept，其中5是新编辑、1是0010原样教师直出。原教师直接通过只计1，不能宣称6原稿通过。0023恢复班主任/学生，删无据姓名班号；0040不伪称事先商量好；0080去无据班号、全班爱好和听说信息，时间地点时长和待回复状态清楚；0100去未给年份，说明牌搭配正确且建议仍待管理人回复。0060原稿放下手未问，与题设已愿意举手的事件不同，root重新写该段已明确标 `synthetic_rewrite_of_given_situation=true`，本次认可新合成版本，不伪称忠实轻修或原文正确。

0010原文直接对妈妈留言，去向为和爸爸到小花园散步，晚饭前回来是计划，拼图已放书桌是已做，署名孩子、六月二日有据。未出现写留言的过程。6份各保G1–G6目标级别，实际scope全为完整实用文书，不加高年级长作文数。必要标题、称呼、祝语和原段落是允许的文书内容；最终Go单段载体处理及学生停止仍单独待验。

限制：0100仍含上周、历史模型、家乡等合理虚构细节；所有6份未来自然query必须明确要虚构示例或给定起草情境，不可因metadata写synthetic就让无信息的真实用户请假、邀请或反馈请求凭空得到姓名、原因、日期与经历。正文接受不等于最终query通过；当前query审批0。

机械证据：新 `data/balanced-writing-v1/body-batch-v9/practical6-independent-essay-scale-v1/reviews.actual6.jsonl` SHA `e9cdafcdabc7720ff2b009d78b35a0c5ea764a463d46ed11be14e78651634a9c`；审计 SHA `7ef3ae1d115c1708c0d170250fbe9b1c4e6b73a8fc209fbcaf4701ffcdc3041b`。真实job/input两SHA、实际raw与source一致、每份edited SHA、完整字符diff和反向重建、逐字审核证据偏移与六marker/640名字全位置零均核验。机械校验不代替语义裁决。root原5候选及raw未动。

状态：当前6份文书正文复审完成，新增父作品0、长作文新增0、正式可训0。跨库独立性/分区/最终自然query/Go导出与停止待门；不由同父多版本或格式控制推6000/3000完成。无本代理GPU/teacher调用、训练、部署或主代码改动。
