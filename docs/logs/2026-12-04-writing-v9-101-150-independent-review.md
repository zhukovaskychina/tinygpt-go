# v9 第二100篇中101–150原稿独立全文审阅

- 日期：2026-12-04，Asia/Shanghai。
- 问题：逐篇确认新原稿的源卡、job和完整正文，重点检查应用文给定字段、物品/人物状态、未知知识和收尾，不以EOS或结构合法认定内容通过。
- 根因：实际存在额外署名、缺少同意/安全步骤、物品状态回退、未知名称被记录为已知、无依据普遍材料保证；另有格式和局部搭配问题。部分文学修辞与合理省略可成立，不能按科学错或空间瞬移硬判。
- 处理：本代理独审原稿，未写这些源卡/原正文；审稿者为AI，并非人类专家。50篇完整卡/job/正文已逐篇读完，未用root初判替代阅读。原文、source job/raw、完整SHA链与逐字证据已写新收据，旧源只读。明确局部修另作候选，作者不自批；2篇需重新设计者隔离。

## 原稿判定

内容判定：**24 accept、24 minor_revision、2 reject_requires_redesign**。109/116仅闭引号格式问题，内容仍accept；按编辑事项计算则22无需改、26局部修、2隔离。26局部修不是26篇科学错误。

应用文共5篇：101纸花说明卡、103野餐便笺、104作品说明、105归还回条内容可接受；102借物便条请求/归还/拒绝方式正确，但指定落款“邻家孩子”外又添“小明”，须仅保题设署名。103源卡本身已给家庭约定，不把“我们约定”当成伪造外部审批；105没有编管理老师签字。

明确问题示例：

- 121“剥好的熟栗子”在后段又“剥开硬壳”，同一物品状态回退。
- 142“不太确定它叫什么”，尚未查证却“记下名字”；另加“没什么药用价值”的无据判断。修改只保观察，不替换成另一未知科学事实。
- 149一次纸胶带揭贴成功后推广成只要不破纸就能反复，破纸就再也不牢，超出这次观察且违源卡。
- 110源卡明确先征同意，原文写妈妈打盹时直接碰；119未挪玻璃杯就继续拍球。局部补源卡给定的许可/安全步骤，不伪称原模型已做。
- 117混写门转动与衣物被水推转；局部改为圆门内衣物转动的可见观察。厂家资料区分电机带动的滚筒与运行时锁闭的门；不借此编本虚构未知机型的完整工作原理。[LG官方说明](https://www.lg.com/us/support/help-library/lg-front-load-washer-noise-the-washing-machine-makes-a-squeaking-noise-when-it-stops--20154713289523)、[Samsung官方门锁说明](https://www.samsung.com/in/support/home-appliances/samsung-front-load-washing-machine-how-to-unlock-the-door/)

隔离127：没有把问题说完整，用“因为”半句和嫌答案长，回去后仍守未讲完的故事，源卡语言目标反转；不能只删名和修引号就算完成。隔离133：空信封内滑出真实信纸并折信，多段动作依赖空/实冲突；先明确空道具或虚拟信纸方案，再重写，不能删“空”冒称忠实轻修。

边界口径：113母亲示范/取下交看可有常规省略，不因未逐次写交接就判单物多持；140已提醒可能有刺并慢嚼，末尾挡所有危险可为亲情夸张，不单凭修辞判绝无刺保证；135只改未来必然盖满的断言，保访客/故事等文学；150只依源卡补家人协助，不从读者年级推断主人公身体能力。122慢拆过程、123空页等源细节变体单报，不虚报全部卡细节实现。

## 新候选及编辑者复读

26个局部候选保原父、grade、genre、scope，含原/新全文、每处before/after/原因、每步bodySHA与完整diff。全部正文已由编辑者全文复读，**这不是独立审批**。

复读发现117换主语后把眼睛比喻挂到衣服，另存v2恢复为圆门比喻、里面衣服转动；135删未来句后“但”转折不再需要，另存局部衔接v2。旧26版本未覆盖。最终待独审组合：原候选26中其余24，加117/135 v2，仍26同父，不计28作品。

## 冻结证据

源：`data/balanced-writing-v1/body-batch-v9/101-200-full-review-input-v1/first50.full-review.input.jsonl`，SHA256 `58feddd98a11c70b48eb4141931bc50c62d16052df9d3cb025f49fd08adc5f8c`。

新目录：`data/balanced-writing-v1/body-batch-v9/101-150-legacy-independent-v1/`。

| 文件 | SHA256 |
|---|---|
| original-reviews.actual50.jsonl | bbc68bb49cb1eb91fcc2cc3cd651402be7a67e23d6a0a712fe06509c4dea74c0 |
| local-edits.candidate.jsonl（26） | 5650f176eb6e1a8879fb417f02dfbead7a7626124bcd42128fa6b17e913316ff |
| local-edits.followup2-v2.candidate.jsonl（117/135） | 926b3c83eb30142f4a8a459d66c79768e4fcd524e11fc34a94d66d3d7e748612 |
| isolated.original2.jsonl | 19c54aa00b92d3a960343cca65669b974b52fde8c3ab639754e2287cab05b576 |

可复核脚本`review_and_edit.py`、`editor_reread_followup2.py`已运行，均拒绝覆盖；`verification.actual.json`另记录逐字引用offset、全部ops重放、候选同父与marker/CRLF检查。源原文件/原job/input/body SHA已逐一核齐，原源复核未变。程序校验不代替上述全文语义审阅。

状态：本分区原稿审阅及有据局部编辑完成；原22无需编辑的正文与26待独审新候选、2隔离分别列清。所有`training_ready=false`、`deployment=false`、独立作品增量0；未编最终query，未作正式Go单段导出，也未运行GPU、训练或改环境。局部编辑须交非作者全文复核，不能把编辑后的gold算成真实教师原稿成功。
