# v7纯正文后100篇独立全文复核

日期：2026-12-03。

问题：Qwen生成的200篇正文不能靠EOS、长度、标点或教师自审视为内容合格；本分区负责body-v7-plain-0101至0200，root负责前100。需保留年级、体裁、完整原文、逐字证据及11项布尔rubric，标题问题必须显式编辑。

根因/发现：逐篇阅读全部原始正文与分段，按题意、因果、角色、事实、语言、重复、数字、完整收束、隐私和体裁/适龄合同判读。原文接受47、小修42、拒绝11；11项内容全通过55，其中8篇仅格式未通过。11个显式题目标题、2个通用故事头、1个非正文写作指令，共14个格式候选；重复句机械flag的1篇实际为三次朗读的有意照应，没有直接判内容失败。年级4/5/6分别接受17/16/14，小修14/14/14，拒绝2/4/5。全部按完整叙事/描写短习作口径记录，不能据此称100篇长作文。

拒绝例：0104打中对手后反判输且后续胜负跳变；0111把影子重叠说成影子变长；0117接力传球角色顺序不闭合；0122食盐刺鼻等事实/动作冲突；0127将“春风又绿江南岸”的绿改成吹；0138把玉兰锯齿叶缘作为辨认特征；0140付钱全额退回却未交代免费价格；0141已听见倒水却结尾壶原来空；0151普通测验中未经合作授权取同学答案被赞扬；0152已知结局又假装未读预测；0159未经许可阅读日记被美化。小修包含局部指代、动作次序、量词、事实措辞和虚构读书卡边界。允许正常修辞和合理故事细节，未以成人高阶反例否定小学近似语境。

处理：源数据不改。独占out/balanced-course-training-20261203/writing-v7-200-review-inputs-v1/comprehensive-last100.reviews.jsonl保留100篇原文及raw段落、SHA、grade/genre/scope、全部11项rubric和逐篇理由；notes.authored.json保存审阅笔记。comprehensive-last100.format-edits.candidate.jsonl仅14条显式位置0删除候选，保留before/after、新完整正文、原/新SHA及剩余语义问题。editor与原reviewer为同一AI，编辑后未获独立复审，不提前批准。reading卡按虚构作品边界检查，真实作品仅主题提及与假托章节分别处理。

证据：输入SHA256 ce208c8268a2409e341afe43d65fe55b62d83e8f98415e10a94fed447aafa575；reviews SHA4314ef3b051c26145a34c94c1a1ac4941b2cbf46a60cdb2034402e2d15fc7c57；format-edits SHA35fe99048338afe32e9357e14029c353fc94646d84363f788ebc095d667313f5。comprehensive-last100.summary.json列分层计数与外部事实来源；comprehensive-last100.verification.json记录2026-12-03T22:59:20+08:00真实CPU一致性检查：100条ID唯一，原body/raw逐字相等并重算SHA、grade/genre一致、11项为真布尔、严格接受与内容/格式一致，14条diff逐条精确回放，与root前100零重叠，冻结输入SHA未变。教师200次EOS属生成来源记录，不是学生Go停止实测。

事实核查primary资料：[香港浸会大学玉兰数据库](https://sys01.lib.hkbu.edu.hk/cmed/mpid/detail.php?herb_id=D00652&lang=chs)记叶全缘；[Tallinn Zoo北极熊适应](https://polaarium.tallinnzoo.ee/en/adaptations/)及[NWF北极熊](https://photos.nwf.org/Educational-Resources/Wildlife-Guide/Mammals/Polar-Bear)分别支持掌面结构防滑、宽掌分散体重，0157仅局部措辞修订。

状态：本分区全文复核及收据核验已完成。原47接受可由root交叉整合；42小修、11拒绝及14格式候选均不能静默变成原文合格。AI独立于Qwen生成器，但不是盲审、人类或专家认证；training_ready=false。未加载学生、未GPU推理/训练、未改教师进程、未部署，代码检查与能力验收无新增结论。
