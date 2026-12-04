# v9 第四100当前93父的自然问题独立配对审查

日期：2026-12-04（Asia/Shanghai）。

## 问题与实际范围

root为第四100当前93篇已有正文内容收据的版本新增自然问题。本次实际全文读93份question、完整body及源卡，分前20/后20/后20/后18/后15取出原文；对60/93及全部完成分别报告实际进度。没有把旧正文批准代替本次题文判断，也没有声称root此前读过这93篇全正文。本代理未编辑这93正文或写新增问题，阅读后只写配对收据，既有正文批准按精确文件/行/行SHA和正文SHA引用，不重新发正文内容认证。

输入：`data/balanced-writing-v1/body-batch-v9/fourth100-natural-query93-candidate-v1/pairs.actual93.candidate.jsonl`，SHA256 `d34161208eda8016549aec59993994cb9e4eec0a69061d8cff948fe678919194`。

父身份账本：`fourth100-body-content-reviewed93-v1/parents.actual93.content-reviewed.jsonl`，SHA256 `eece66ac15c7b033d005b76e5591144a9a79be7cef0546e6d6d16b6d5de99084`。

## 结果、根因与处理

91接受、2需局部改题、0拒绝。322题名边整理花边哼歌，而实际动作是卷包装纸、折蝴蝶结和整理彩带，建议收窄到整理包装纸，原正文不动。400题名向明天借来一小时，正文请求被拒且最终不挪时间、改今天一小步明天继续，建议表达想借的愿望，避免题面预设已借成功。这是明确题面与已发生状态的配对修订建议，不宣布文学反题一律不可，也不替root写好后自批。

7应用文301–307实际全文核验：观察叶破原因未定/未见虫不推出无虫害；三草稿获准再展示；组长一人改四人合作；家长加孩子二人到场不替主办方确认名额；同意/不同意/未回复不视同意且仅按同意范围录音；借三还二余一明日按约归还不是丢失；自愿捐书先登记、非全收。每篇日期与落款均相符。

普通人物年龄不从target年级反推。木汤匙米饭引号、太阳花/小风/梦戏/掌声小袋、竹影与门框、冬阳红砖等文学或幻想不硬判物理错；日常交接、回忆和位置变化不以未写所有步骤视为必然矛盾。385是玩偶自绘图而非真实导航；386饭后座图已问母亲位置再改；398两人明确答应后影才上色；399纸偶另用小灯而主灯不改。381晨景当天晚报的称谓仅另列可选待核备注，具体发行时地未核，不据此推翻既有正文收据或新增专业事实门。

## 证据与验证

输出目录：`data/balanced-writing-v1/body-batch-v9/fourth100-natural-query93-independent-v1/`。

- `reviews.actual93.jsonl` SHA256 `a8bb0da83f6d66893bac867e903b9f446951cbb779bceee41173a6861f3efc9d`。
- `summary.actual93.json` SHA256 `03b774af7802658159de2ba122f65a52e642c5737eaaba49c887723e39f0a2ef`。
- `artifact-index.json` SHA256 `325493ad40f67a0fbe9cfb22a1e506c1aae35c769f0a356fded9158083bed25d`。

每份包含全部实际题文、父/grade/genre/scope、原query/raw/derived SHA、6项配对判断、逐字证据偏移。`prior-body-approval-bindings.json`逐93绑定原有正文收据文件SHA/实际行/规范行SHA/准确正文，不重用另一版本。335耳罩另外绑定其精确v3候选SHA与非编辑者全文收据。

CPU验证命令：`python scripts/review_writing_v9_fourth100_query93.py`、`python scripts/review_writing_v9_fourth100_query93_notes.py`、`python scripts/review_writing_v9_fourth100_query93.py --finalize`。校验candidate/registry各SHA和父全字段，raw/derived/query/messages、六标签零、93引句偏移、ledger manifest所有source SHA、原正文批准行及body精确匹配。首次复用脚本粗替换数字时误动SHA常量，启动校验在建输出前拒绝；恢复精确给定SHA后通过。最终校验又识别原root收据接受值名为`accept_original_candidate`，核实实际schema后显式接受该既有通过值，没有放宽为任意非空裁决或跳过正文绑定。

## 状态

此93份题文独审已完成，322/400待问题作者修订并另交独审；零编辑、零新父，`training_ready=false`、`deployment=false`。不等于Go编码、停止、全局去重、独立作品、split/曝光/预算门或学生综合能力通过。AI全文审不是专家认证或学生评测。本阶段无GPU、HTTP分页、模型加载、训练/部署/提交，未修改冻结源或训练推理路径。
