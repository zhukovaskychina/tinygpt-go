# 旧1939剩余原源逐篇本地忠实校对

日期：2026-12-04（Asia/Shanghai）。状态：部分解决，持续按原序20篇校对；没有学生训练、模型/环境/部署改动，没有GPU或外部API上传。

## 问题与根因

用户要求旧1939篇作文逐篇校对，不能用8119库存扫描、哈希或教师输出代替真实全文审阅。已冻结来源索引中，216个父有精确原文AI全文审证据，另4个父只审过脱敏变体，1719个父未发现所列有限历史账本中的源/变体语义审证据。216并不是216篇合格课程，旧编辑批准亦不是课程/隐私/自然题目最终批准。详见 `2026-12-04-legacy1939-source-review-coverage-index.md`。

## 第1批：原序剩余20（完成04:44:42+08:00）

输入：`data/balanced-writing-v1/legacy-remaining-batch001-local-editor-v1/inputs.original20.local-only.jsonl`，20行，SHA256 `3a36aac01bc5e86e8d7b6ee582071477261e52e262d1269272021133db93895f`。依冻结1723待读列表的前20原序选取，原grade为G01=4/G02=8/G03=7/G04=1，未调年级。每篇正文与1939原选择账本精确全文SHA匹配；源索引绑定原train物理行/行SHA/整文件SHA、BNU原行与原grade，原作者/学校/URL只保留本地指针，原文件未修改。

本代理实际逐篇完整读20原文，写11份局部校对候选、9份源问题隔离，并完整复读11新正文。保留原事件、角色、结局；删除字数尾注会在操作链明确记录。每个隔离有正文逐字证据，不用新故事填补。主要隔离原因是损词不可唯一还原、救鸭/喂食角色与物件连续错乱、冒险中段缺失、事实出处/生物具体因果未核。专业未知没有伪称证伪或全专家通过。兔子短长尾互反、今天请客后跨季种桃为源状态待核，未以桃树快长这种童话时间压缩单独否决。蚂蚁故事原“搬起来”紧接“根本搬不动”明确单蚁失败，因此局部补“想”澄清意向；最终集体搬运成功与鹅卵石金牌原结局保持。

保留小动物拟人、纸壳/鬼怪/超能力、蛇作桥、鹅卵石作金牌、汽车被解剖的拟人和社交夸张；不擅将独眼龙凶恶但失明的外观改为另造一只眼睛，不把一孔桥改成新桥形，不改变拖地后扫地、孙悟空饮酒/成人叙述者年龄或补课情绪。森林故事人物“食物/草”的词义含混原话保留并显式课程适用待审，不能转真实科普QA。局部编辑不等于所有正文内容适用已通过。

冻结结果在 `legacy-remaining-batch001-local-editor-v1/frozen-full20-v1/`：

| 文件 | 行数 | SHA256 |
| --- | ---: | --- |
| reviews.actual.local-only.jsonl | 20 | 2dc72181e1b3df4eef25695d09d8303aebb82b633fc0b91bc3016577f836941d |
| candidates.actual.local-only.jsonl | 11 | f7be27ea906d116283caf03f6ae70b0a0ed35faa7d244435fd626ad56e755eb1 |
| isolated.actual.local-only.jsonl | 9 | a51b44a7dd40bb0b7bfab65b1eb9565aa006b337e88ada3b1f593a7feebad113 |
| manifest.local-only.json | — | 98ba3ace19f293dca97763f593d846980bfce28c3cf97b8c4c5d5a70e87b0a1c |

完整原/新全文、每步offset/before/after/前后正文SHA、完整diff、原grade、原父、题名与原题不等于合格自然query的口径均保存。本代理是编辑者，不能自批，所有候选 `independent_review_pass=false`、`training_ready=false`、`deployment=false`；20全为既有1939父，新增父0，非盲测。

新离线脚本 `scripts/freeze_legacy_original_local_copyedit.py` 明确输入是本地精确原源，不伪造旧200教师job字段。首份内部作者spec漏列1个已读的缺情节隔离项，数量断言拒绝输出；已保内部spec/v2并补齐v3，正式receipt只由20项完整v3产生。首次相对路径处理报错发生在输出之前，改为resolve后完成，未覆盖既有产物。v3作者spec SHA `c0b5ddd6eeb9e44f8852116b132d59b1926325dc4277f5ca778cccc3333751db`。

复核命令：

```powershell
python scripts/verify_legacy_local_copyedit_receipts.py data/balanced-writing-v1/legacy-remaining-batch001-local-editor-v1/frozen-full20-v1
```

实际325步操作全部正向/反向重放、完整diff、正文SHA、证据quote位置、grade与ready门断言通过；六标签/CR均0，候选最长732字符，未截断。此为机械完整性验证，不能代替语义/隐私/题文/最终编码验收。没有触及Go训练/推理代码，无需把代码测试当能力通过。

来源许可按冻结记录：BNU研究/教学用途并保归属，北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目；不是新法律意见。所有新产物local-only，不外发未完成隐私审的旧文。

下一步：交root非编辑者全文复核这11候选；本代理不中断继续原序下一20。精确原文“已读”计数216+20=236，严格原文待读1723−20=1703，仅更新读取进展，不能称236篇合格作品；仍需跨题族近重分组、自然题目、隐私、拆分和最终编码验收。

## 第2批已落盘及用户授权范围变更后停止

第2批为原待读序21–40，输入 `data/balanced-writing-v1/legacy-remaining-batch002-local-editor-v1/inputs.original20.local-only.jsonl`，SHA `6a6f5b082c75d71494bce56706c3ec82975f4abbe02e6a8fd9e74783017087c3`。20篇原文已逐篇完整读，15份局部候选及5份隔离于2026-12-04T04:53:21+08:00写入 `legacy-remaining-batch002-local-editor-v1/frozen-full20-v1/`：候选SHA `ba1343ad173c17ca2d7d8d313d1411b029ce5a25aa12f6bccfeaf22ea7b6674a`；20原审SHA `1b6239657f00844a2877bede90a562e0c9d58b5d53c45427ef523e97a1558622`；5隔离SHA `a0d8948bc14f37be99feface7182d819475c65a517f3779e0e2b11c8052416be`。原年级G01=8/G02=6/G03=1/G04=2/G05=3不改，原/新全文、来源链与操作diff已落盘。冻结器做了源/index/原body/grade校验及生成时正向操作重放；尚未运行额外的独立反向重放验证，也未获非编辑者批准，不能把此批机械/语义状态夸大为最终通过。

主任务随即转达用户新的明确授权：**“这些作文可以保留，不需要检查错别字，只需确保作文格式和蒸馏的类似，减少工作量。”** 因此本代理在当前文件已完整写完的CPU安全边界立即停止旧1939的所有错字校对、润色与逐篇内容复审；没有启动下一20，也不再执行此前0009/168局部跟进。历史编辑/审稿/隔离与原冻结文件均保留，不覆盖、不追认或抹去旧判定；但旧内容校对/审稿完成不再是保留这些作文的前提，原文读取剩余数也不再是当前待办门。

后续由root按新 **user-authorized format-only** 口径，从既有冻结 `plan/legacy.sources.jsonl` 提取原 `original_row.messages` 与原父/来源构建新课程版本。需查的仍是格式/编码、六标签零输入、机械去重/题族分组和配方曝光；不扩到8119，不重写数千旧文，不借此次口径改变启动训练。全部本地审稿/编辑产物仍 `training_ready=false`、`deployment=false`、新增父0，未上传GPU/外部API。此停止是用户主动收窄工作范围，非代理以预算或困难放弃原任务。可继续承接主任务另行分配的CPU工作。
