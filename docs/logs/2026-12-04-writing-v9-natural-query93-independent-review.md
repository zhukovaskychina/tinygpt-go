# 2026-12-04：v9自然query与93正文独立配对审

日期：2026-12-04，Asia/Shanghai。

问题：正文来自其他作者有限独审后的registry，root新写自然问题，不能由问题作者自批，也不能只比标题或跑字符串合法性就说语义配对通过。

根因：原问题尚无独立全文配对审。发现一处题名比实际收纳动作更窄，其余自然问法允许多种合理叙事，不需虚构唯一情节。未发现六种任务标签或依赖图片输入的新增要求。

处理：全文实读93组实际query与完整raw正文，保留grade、genre、scope、父ID、问题/正文hash、逐条具体判据和双侧逐字证据；没有改query、正文或registry。年级按读者目标，不强制主人公同龄。幻想题按童话读，普通比喻、通感和合理省略不作物理硬错。题目允许虚构，不把普通家庭小事冒称用户真实经历。

输入 `data/balanced-writing-v1/body-batch-v9/natural-query93-candidate-v1/pairs.actual93.candidate.jsonl` SHA256 `5d4e9a56598ebe15866ed7627fae314e8d29df613d1ecefc069a79d260f8a563`，对应实际registry `body-content-reviewed93-v3/parents.actual93.content-reviewed.jsonl` SHA256 `033b9794cd10e49c52d0d5388a6c76bbf9582cd1303fcf92908f8ca8410b295f`。

结果：query配对92 accept、1 minor、0 reject。第89行/body-v9-plain-0095题名“折叠在抽屉里的布棋盘”，实际正文的收纳反复写卷成蓝条，建议问题题名放宽为“收在抽屉里的布棋盘”或改卷起，不自行改稿；不是断言同一布不能有折痕或既折又卷，也不是确定物理错误。

6应用文（留言条、请假条、游戏约定、自我寄语信、邀请信、反馈信）均明确虚构范例/虚构班级，题面给足需要的日期、对象、事由、地点或建议、署名，实际正文逐字段对应；文书题直接写文书可含文书名称，不按一般短文只正文误删名称。未将虚构日期或门牌当真实用户信息。

正文旁注与query裁决严格分开：body0027纸套暂放草地未写收走，只是可选澄清，不能由未写步骤断言已遗弃。初阶段措辞过重，最终receipt保留旧旁注并明确收窄，不覆盖阶段文件。body0044叫号引句确有ASCII闭引号与中文开引号不配；body0056搪瓷杯修补/内刻线、body0075琴弓尾部“金属箍”称谓仅为待核或术语歧义，不据未知风险新增护理/法规门，不宣称已污染或器械必不可能。旁注不把学生内容打零，不推翻原registry，也不视为原文质量重新认证。具体原文由root另行裁决。

证据：输出 `data/balanced-writing-v1/body-batch-v9/natural-query93-independent-v1/`，`reviews.actual93.final-v1.jsonl`保存全部原始pair与独立逐条判断，`summary.actual93.json`列六应用文字段核对、唯一query小修及单列旁注；`artifact-sha256.json`冻结输入与输出hash。阶段receipt保留。归档脚本 `scripts/review_writing_v9_queries93.py`。

验证：93行无漏无重；93问题、raw正文、单段衍生SHA与源registry逐条一致，双侧引句均在原文；从实际 `prompt_contract.TASK_LABELS` 导入六标签逐处断言为0。第一次归档预检曾误用registry键body而报KeyError，尚未创建输出；修为实际`derived_single_paragraph_body`后完整绑定通过，未绕过哈希。只做CPU文件校验，没有GPU、模型加载或正式训练。

状态：本次有限query配对审完成，一条建议局部改问法后另审。92接受不等于Go实际最终encoder、全局去重、独立作品数、实际学生参数预算或开训通过。所有产物 `training_ready=false`、`deployment=false`；不是专家认证或学生能力评测。

## 阶段二：两条后续版本全文配对

root新输入 `natural-query-followup2-v2/pairs.actual2.candidate.jsonl` SHA256 `48f29d4c7b8ed19cb1b7624d953046a30cd13d7085cc514a5c29d91e90f07814`。完整重读两个实际query和正文：0095新自然问法“介绍家里一块旧布棋盘”不再限定题名或折/卷，正文不变且具体外形、使用、收纳和父子陪伴满足；新问法不是本代理所写建议题名的逐字复制，可以独立审。0044原问题不变，唯一ASCII闭引号改中文，全文事件未改，配对仍成立；这一字符修复如实标修复核验，不冒称新独立情节。

两条均accept。源旧93及阶段receipt不覆盖；替换后仍93父，不是95篇。输出 `natural-query-followup2-independent-v1/reviews.actual2.jsonl` SHA256 `fe2cb9ff597dc9f2c2449f2a3350ac6a623181a1afd76302058f78d959eda7be`，`summary.json` SHA256 `71c26455e62666f800401deed957d94289edca9194ba057b3e76eaff7afbb82e`。逐条源pair前SHA、当前query/body/raw SHA、单段衍生与实际六标签0已验证。全局正式gate仍false，未GPU/未改源。
