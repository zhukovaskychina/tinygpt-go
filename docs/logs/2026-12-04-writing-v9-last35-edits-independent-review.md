# v9 第二100后50中35篇改稿独立全文复核

- 日期：2026-12-04，Asia/Shanghai。
- 问题：root实际35篇局部改稿需要非作者全文复核，不能依原裁决、EOS、ops合法或文本长度直接放行；文学修辞、动作省略与明确机制主张要分清。
- 根因：大部分编辑已消除目标缺陷；仍有完整方格板动作措辞、姓名替换残留、音量调整意图不清，以及额外角色称谓的合同歧义。格式修不能算35篇科学错。
- 处理：本代理为AI独立审稿者，并非这35篇的源卡、正文或编辑作者，也不是人类专家。已逐篇读完整原文、新文、源卡与ops，读完整system和各grade/genre的完整prompt；同组剩余prompt已验证仅题名与卡不同。未用root初稿判定替代阅读，未改任何候选。

## 阶段一：35篇v2独审

输入：`data/balanced-writing-v1/body-batch-v9/101-200-last50-root-editor-v2/edits.actual35.candidate.jsonl`，SHA256 `74d331633fd193947baf6c0d2079fd502f6105a6ce374b4c6b02e48d7ca914a6`。

原源分区：`data/balanced-writing-v1/body-batch-v9/101-200-full-review-input-v1/last50.full-review.input.jsonl`，SHA256 `46ae17b1f9ed93422b02b5737c97720f1c68b14d9cfdded507024868e7dba3ef`。

**正文内容32 accept、3 minor_revision。** 198内容可用，但另有源称谓合同澄清项，故综合为31 accept、3局部修、1合同澄清。未新增整篇隔离；原5篇重隔离没有进这35篇，本次也未审它们。72项替换逐项重放了出现次数与before/after SHA，原/新全文、父、grade/genre/scope、job/input/body和源文件各SHA全部核齐。

具体意见：

- 179“板子被裁成了整齐的方格，每一个格子都画得方正有力。”原卡是有方格的完整板，裁成和画格易混，应明确板上画格。仅要求表达清楚，不宣称原来裁成网格绝不可能。
- 186“同桌同伴歪着头”是姓名替换后的重复称呼，应统一一种关系称呼。
- 194首轮“顺时针拧了一小格…还是有点大，再调回去一点”没有明确源卡的先调小；不假设未知旋钮顺逆对应增减，只建议直接写先调小、仍大再调小。
- 198“小云”是新姓名还是拟人云未交代，按只用给定关系称呼的源指令应澄清。此为称谓合同项，不是泄露真人身份或整篇幻想机制错误。

边界复核：167的河对岸可指棋盘楚河汉界对边，不推为隔实际江河下棋；161的魔镜看闭抽屉、雪在窗外化雾属童话，不作升华科普或暖屋雪不化的错误；168玩偶观众与无正式舞台排练成立；174原位变化角度可为朝向/蹲姿改变；191上周画与五岁题字不能只凭读者五年级就硬判时间矛盾。194聚光灯下黑板的描写可表达低调存在感，不另据此硬判光学错。

源细节另列：156折起写卷起；162只写爬盘沿后收盒；173原卡拍照片实际录视频；180原卡写回忆在背面实际写正面题字；196原卡问主人实际问有见证的衣架。内容可用不等于所有原卡逐项实现，后续query须与正文一致，不能把源卡暗含事实偷作已发生的正文事实。

收据目录：`data/balanced-writing-v1/body-batch-v9/101-200-last35-legacy-independent-v1/`。

- `reviews.actual35.jsonl`：SHA256 `4e79bbecd962c730ae909648fc5af04adbbab716690e6f84c63d1f67ad14f201`。
- `needs-followup.actual4.jsonl`：SHA256 `7a52d3346f847dcf49687d71eecf829e60f2842060af8b8f84e80e19a8c6da09`。

## 阶段二：4篇followup v3全文复核

root另作4篇新版：`data/balanced-writing-v1/body-batch-v9/101-200-last50-root-editor-followup4-v3/edits.actual4.candidate.jsonl`，SHA256 `feea2d0d7a4b68d489cf248368699769802bff91136e87dc8c9cca6293fdad42`。

179改板上画格；186改单一同伴称呼；194明确先调小与继续调小；198改小主人。已再次完整读原/上版/最新版/卡/job，重放`prior_root_operations`、`followup_operations`及完整`full_original_to_current_operations`，确认两阶段和直接全链均重建一致新全文。四篇最新版内容均可接受，未见新增明确角色/物品状态错误。198的第一人称帮助者变成风铃草帮助第三人称小主人，仍明确单列source coverage变体，不伪报原第一人称要求已覆盖。

补充收据：`followup4-v3.reviews.actual4.jsonl`，SHA256 `1549286994139fc351712613f612f87a053aea587070300df2cd07175cb1d533`。

最终选用应为首版31篇综合接受，加四篇v3替换对应父；仍**35同父、增量0**，不是39个新作品。原35首版32/3及合同1的测量保留不改。

## 验证与状态

```powershell
python data/balanced-writing-v1/body-batch-v9/101-200-last35-legacy-independent-v1/write_receipts.py
python data/balanced-writing-v1/body-batch-v9/101-200-last35-legacy-independent-v1/review_followup4.py
```

脚本均已执行并拒绝覆盖。收据保全原/新全文、逐字quote与offset、源job/raw及操作链。最终再次核验引用、SHA、marker/CRLF及源文件未变；程序校验仅验证合同与追溯，不代替上述逐篇全文内容审阅。

状态：本次35篇及4替换版本独立复核完成，未自行编辑或自动写回通过标记；全部`training_ready=false`、`deployment=false`。最终query、语料去重、名字留出隔离和训练包验收另行完成；未运行GPU、训练或改动环境、teacher代码及生产产物。
