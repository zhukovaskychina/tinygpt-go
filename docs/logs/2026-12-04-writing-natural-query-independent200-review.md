# 200父作品/400自然写作query独立审核及局部修复复核

日期：2026-12-04。状态：前200父正文的两种query全文审核完成；局部修复按独立性分开留档。未修改正文、冻结query候选、年级、父作品或split；无网络/GPU/模型推理/学生训练。

## 输入与角色

目录 `data/balanced-writing-v1/final-query-authoring337-final-v2/`。`queries.actual337.candidate.jsonl` SHA256 **d37e623620f2915bf665a5b817a000edddd6cd4083b251841c3a04790cd7fa9c**；这不是manifest自身SHA，`manifest.json`是 `70c00b5c27dab74840d34d27cc7ad62dd91ce911bb3a88093a4f41717bd15056`。

逐篇读取四份50父输入，SHA依次：

- 001–050：dd3689af124277b5530c9fa59aa066fc3d9b04a068bb82bc4afbed73ee714d54
- 051–100：3320605d8c8825e9bc087ffae5474e500e5c2d84470d26bd605e3cadc8e86ac2
- 101–150：bbbd20e2b1734189c6b76baf6d2ecb6b6ffc87b33239786d94a831377f93de8b
- 151–200：b18adc9347204d3666a1e5744c57349fa8a0bb8d99950d41c824956faae53a91

200父共46105正文字符，400个variant。机器前置核验实际六个正文源文件SHA、源row canonical SHA、逐body SHA、query SHA及source_full_input SHA全部精确对应，未拿作者“已读”声明代替阅读。审核者不是原query作者essay_scale；部分历史正文曾由本代理编辑，**本轮只独立审query-fit，不把自己旧正文重复认作新独立正文认证**。

## 主审核结果

新目录：`data/balanced-writing-v1/final-query-authoring337-final-v2-independent200-v1/`。

| 文件 | SHA256 |
| --- | --- |
| reviews.actual200.jsonl | 8649b2e0f76c15eae7916f7c20935bbef10e57f18add44f5e4f93e506be098fd |
| summary.actual200.json | 7f957e4e6ff70519b9908ce0be6352bb4ef4ae6dc15ea1ea3a7883cdb13bf64d |

分50篇全文进度及原始分批收据均保存。最终 **394 accepted、6 minor、0 reject**；open_title与grounded_context各197 accepted/3 minor。一次口头累计加法曾写错为294/6，已立即更正；实际逐条收据未受影响，最终由程序统计。

六处小修，每条均保实际正文和逐字证据：

| 序号 | variant | 实际差异与局部建议 |
| ---: | --- | --- |
| 12 | grounded | 原只写妈妈请我坐小凳，未写妈妈也坐；改为妈妈让我坐窗边看鸟。 |
| 25 | generic | 原主要调整既有信封口，不是新做整个信封；题目收为《调整信封口》。 |
| 40 | grounded | 实际重排架上图书，试排书架易误指搬家具；明确重新摆放图书。 |
| 93 | grounded | 实际本子角有光斑、橡皮旁有短影；消除本子和橡皮旁都有影子的歧义。 |
| 122 | generic | 山路片段未突出转弯处的特定观察位置；题目放宽《山间小路》，不是当作事实冲突。 |
| 190 | generic | 只有招领正文，未具落款/日期；query限为招领启事正文，不认证完整规范文书。 |

通过项也逐条给理由，未按字符串重合机械批准。以事写人、第一人称自画像、状物与叙事交叉允许合理表达；源grade是读写目标而非人物年龄。#20/26等片段未强求完整文章；#71只请求说明多找钱未要求对方已退；#77待查信息未改成已证事实；#85调整任务没改成植树已完成；#155明信片“想寄”、#177“期待做模型”、#200“先试行”未变成已完成。#167虚拟地图、#179路线卡是写作介绍，不是假识图或需给原图才能算路线的题。#184/185明确幻想文种，非画框/纽扣现实科普。景物拟人和夸喻不当科学机制错判。

一组重复query（如“帮我写一张便条”）对应不同合法文书情境，按同题多解保留，不判作事实冲突或删除作品。两个variant共用同父正文，不能把200父算400个独立作品；最终曝光仍需parent/doc ledger。

### #190源scope缺口单列

源grade1、historical declared scope=完整实用文书、split=`construction-isolated`均保留。实际只有32个Unicode字符（含标点）的招领正文；未增加署名/日期，也未更改原scope合同。`scope190.separate-diagnostic.json`明确 **完整规范文书认证false、正式完整作品计数eligible=false**。把query缩为正文不能反过来宣称原source完整文书通过；没有扩全局scope taxonomy。

## root局部修订复核

只读root新候选：

- queries6.candidate.jsonl：74d206ddef65b992c80588ad4f1e741a1657f22bbc3030eba3203ffb1c2254ba
- body324.candidate.jsonl：718332ba654794c6f1fa8751ed38875242f30a7e883bbaea1672a9731eb1f99e
- native0006-query.candidate.jsonl：bbcb33fb6c67898ac6941eb4fb6da1cb1fd5bf58c6bba8d981dc763e39b7281a
- query190.candidate.jsonl：d57a1f7991815e5122c529f01a14e06f7c89da52a61580da25367510017446d7

新收据目录 `data/balanced-writing-v1/query-body-root-local-corrections-independent-v1/`，summary SHA **1cc042629334067722199eb52dc398bdc4bc70ac66cbe62fb18da5b7da4f95e9**。完整重读全部相关正文、324旧新全文与diff，核实际源文件/row与body/querySHA，不只核哈希。

独立判定：**265 query通过、324正文/新标题/两query通过、native0006 query通过**。265确实从垃圾袋取出集体画保存后分其他物品；324改为同张纸继续，与老师建议及最后完成那张画一致，新题只说鼓励尝试不虚加收藏旧作；native0006“得确认/次日查词典/先查再讲”支撑遇疑问先确认，不把不确定原因强定为遗忘，不重判人物性别/年龄/文学。

12/25/40/93/122五句逐字采用本代理先前建议措辞，因此本代理是该修订措辞建议作者，虽已逐文核实修复成立，**不能冒称新独立于修订作者的认证**。190同样属我原建议的修复核验。对应状态为`fix_verified_not_new_independent_approval`，独立decision=null；root已另派第三审稿者。不是因流程停止工作，全部修复证据已落盘。265/324/native0006不是我的修订措辞，独立身份单列。

## 核验与边界

`scripts/review_writing_queries200.py`冻结源绑定并归档手工判词，`scripts/review_root_writing_local_corrections.py`核局部diff及署名独立性后归档。实际200父/400variants的全部grade/scope/parent、body/querySHA及逐字证据重新验证通过，原文本均未变。`validation-and-scope.json`保存完成时间与文件SHA，`input-binding.json`保所有实际源文件SHA。

本轮没有新模型能力成绩，没有把作者自审当独审，也没有批准整个337或新teacher稿。小修待新版本复核；root选variant、split、parent曝光、内容预算、最终codec与正式训练门仍独立验收，`formal_training_ready=false`、`deployment=false`。
