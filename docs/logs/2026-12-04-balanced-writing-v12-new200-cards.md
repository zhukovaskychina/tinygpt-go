# v12新增写作情境与学生问题

- 日期：2026-12-04。
- 问题：继续用户明确的作文补量范围，6000独立train作品及3000高年级完整习作目标仍未由卡数证明；root现有常驻教师可生成下一候选，CPU卡准备与全文审核须衔接。
- 原因：旧候选暴露真实角色/状态/因果错误，梗概被冒充完整原文，游戏通用尾句向无图游戏引入布局，部分常见事件只是换物。仅EOS、格式或卡片数量不能作质量证据。
- 处理：新body-batch-v12与父0801–1000，先100后100。沿用三类已核合同，普通收束多样，阅读明确原创梗概、未知与个人理解，文书直接成文且给虚构字段。只为确实需要图样的未来游戏选择布局约束，本批两游戏无该尾句。没有修改旧冻件、实际raw、模型、worker或学生路径，没有GPU调用。

## 阶段一：801–900实际冻结

实际100卡grade10/13/17/20/20/20，六类记叙35/写人19/写景17/状物13/幻想11/应用5；15阅读反思覆盖12关注，2游戏介绍另标实际说明目标，5direct文书。前100不是预称100独立成品。

旧源实际读取v5的300、v7的200、v8的200、v9的400、v10的200、v11的200，共1500，ID/title+brief/brief精确唯一各1500。各源SHA在old-card-source-dedup.actual.json；字面唯一不是语义独立证明。本人读100卡及初检top2全文，24有据局部修订、3处新近邻后具体事件调整、7处夹口状态或正面措辞修订均保before/after。修订后只补读新增/内容变更的近邻，不因正常主题的高分无界重算。香皂、夹子、球拍、节庆摊位、校园、借用幻想等共有主题仍标风险，待真实正文全局合组。作者不是独立卡或问题审批者。

初检辅助器曾沿用v11临时候选ID前缀，留原初检文件；v2辅助器在正式冻结前改为v12-card-08xx，实际冻结卡、父、job、自然问题全量核身份正确。一次PowerShell内联脚本引号错误在写入前失败，无生成/上传，改用新独立Python帮助脚本。未改旧源或冻件。

冻结目录data/balanced-writing-v1/body-batch-v12/801-900-frozen-v1：

- cards.actual100.jsonl SHA256 `ee46ae81dd22e6a05751551a3fe2435aa0d4014b6a8bb5673b5f80e98fa0c3de`。
- jobs.body.jsonl SHA256 `0f23a266a006c60bf441787ae5b0373d4a5354c3433572f0938f9c415266202b`。
- student-questions.actual100.candidate.jsonl SHA256 `3a088e2cc332cfe910b7022bd0bc31eadb37ee2f234f1d49a90ad2d535583075`。
- manifest.json SHA256 `35829a63456b495bb8d70c46aeed4bb3caa57544be5c1cce35c816e0c1d44f8c`。

T0，cap500×27/1100×35/1500×38，共109000仅上限，brief63–83字。freeze_first100.py执行前拒覆盖，随后重读产物核100 card/job/input双hash、QSHA、父绑定、字面证据offset及whole-job合同。7个负控覆盖两类误套creative、JSON/plain、强制反转、游戏误套经历、梗概伪引原文、无图游戏强加布局。教师输入与学生问题六marker及640封存名字全位置0。

普通学生问题为短题+明确虚构，文书给具体字段，读感给原有梗概，游戏给全必要规则。每条query_review_pass=false、actual_body_sha256=null，等待root实际raw精确join，由非作者同次全文审实际题文。无自批、无伪raw，不因卡片数、派生或版本增加独立作品数。

## 状态

两批200卡与问题已冻结并交root核验，实际成品质量、跨批独立性、分区、编码/曝光与学生Go停止仍由真实结果另审，training_ready=false、deployment=false。数据准备检查不等于推理能力通过；未改变训练推理代码，无需重复无关Go或历史昂贵探针。

## 阶段二：901–1000及全200卡索引

后100实际grade10/14/16/20/20/20、六类35/19/17/13/11/5，15梗概反思12关注、5direct、2游戏说明。旧池实际逐源读1500+前100，共1600，ID/title+brief/brief精确唯一均1600，sourceSHA在old-card-source-dedup.second100.actual.json。全部初检top2读完后，26处修订含旧橡皮/木陀螺用途观察、图书室问路、两次递画、日历留一天等具体同情节替换，另修时序、文书总量包括借出和正面措辞。只补读改后新近邻与5张未改但近邻内容变化的卡，未为正常主题无界循环。物品相同、游戏共同创作、校园节庆等仍保风险，卡不认证成文独立。

`901-1000-frozen-v1/`：cards SHA `a61e1cdcbb0bc87564b5c4c5e2a69a30fa1ba5d1b2d0fd04e9201e6542e1b194`；jobs SHA `9984c43d6b5c69d9f970e140cb4ce8e0da46e5958542cb1ea267309c3e386cc2`；questions SHA `fee1e9ec214105527005789637a9b7f7e7eaddc6edf31b7591c9e76ea7f6bd59`；manifest SHA `d96bc0260aef1c901c5ddce1b842b638f36b165da056dc9d18a99749bd2e39c8`。T0，cap500×28/1100×34/1500×38=108400仅上限，brief62–87字。freeze_second100.py、verify-frozen-second100.py与落盘重读核公共schema、100父/card/job/input双hash/QSHA/证据offset及文件SHA通过；7负控、六marker与640名字全位置0。未生成任何正文伪raw，actual bodySHA=null，Q均作者未独审。

全200卡only索引 `cards200-registry-v1/registry.actual200.jsonl` SHA `8c0cf49a1a40c741d118bed0d74f59c69eda8de662f90655c24c401be6d3441f`，总grade20/27/33/40/40/40，六类70/38/34/26/22/10，30梗概读感、4玩法说明。未覆root实际成品账本，不把卡数、编辑版本或派生当新合格作品。

root随后给出明确v13授权：当前统一3209父、G4/5/6=513/477/283，旧1939仅format保留且高年级405，尚非内容或完整性全认证。未来新200倾斜G4=50/G5=60/G6=90，各半25/30/45；只改作文内部新选材覆盖，不改essay20%全局比例、不训练。本代理停止旧校订，不回改v12冻件，按该新授权另新v13准备卡，仍root统一GPU。
