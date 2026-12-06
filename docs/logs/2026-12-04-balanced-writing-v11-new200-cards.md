# v11新200张写作卡与未独审学生问题

- 日期：2026-12-04。
- 问题：用户补够小学综合写作语料的6000独立train作品/3000高年级完整习作目标仍未达到，需要持续增加可审候选，不能以生成数量、97配对数或编辑版本数当合格独立量。
- 准备依据：root实际回报v10前100为100EOS、25292输出tokens，后50原稿30A/17局部/3隔离是开放探索；97配对含不同版本及待编辑后复核，不是97个全局独立作品，更不能外推97%最终通过率。
- 原因：已有候选仍有情节/角色/数值/事实错误、同主题与真正同情节混杂，以及玩法介绍被套纯叙事尾巴等生成合同风险。新卡不能替代实际全文验收。
- 处理：新body-batch-v11与新父0601–0800，旧冻件/worker不改；先100给root统一排现有常驻教师，再续100。增加校园、运动、节日、同伴、成长遗憾与自创游戏说明。沿用现有creative/reading-reflection/direct-document三类system，普通虚构可合理姓名、640池仍扫描；正面情境不附长排除串，不一律禁止小失误或转折。

## 阶段一：601–700已冻结

实际100卡grade10/13/17/20/20/20，六主类记叙35/写人19/写景17/状物13/幻想11/应用5；80普通/幻想中包含3自创游戏介绍，另15阅读反思和5direct文书。游戏说明实际教学目标单列，不伪称纯叙事；完整作品等级及高年级数量由真实正文决定，桶内标签不替代质量门。

旧源实际逐文件核验300+200+200+400+v10当前200=1300行，ID、title+brief与brief精确唯一均1300、0精确重复；各源SHA和结果存old-card-source-dedup.actual.json。不等同1300个语义独立作品。作者读100卡与初始top2全文200次，必要修订后只补读新增近邻，不为普通同题材高分自动拒绝或无界循环精修。13处事件/状态修订、2处二次修订、1处再次换重复框架、1处两次雨时间澄清全部存before/after。共同课程表、跳绳、操场、节庆散场等风险逐卡保留，等待实际文本/情节合组，未证独立。

最终路径 `data/balanced-writing-v1/body-batch-v11/601-700-frozen-v1/`：

- cards.actual100.jsonl SHA256 `8479cbe13ef47f22aad6602f03354578e7d4cdd0f1dcf776f749f256dfeaa5a1`。
- jobs.body.jsonl SHA256 `2945c5ad74ede8f23495560cd12af852f0cb0217fce7f2f786b2c6ce9967cc06`。
- student-questions.actual100.candidate.jsonl SHA256 `d425732cda2a21a018d02904b7dad5782e64f066114bfa69b2c76d3f643bdc2e`。
- job-input-hashes.actual100.jsonl SHA256 `c90c357579830340ca6a12ebbde5cb79a5deb68c100eaf3f84ee38259a3615ee`。
- nearest-audit.actual100.jsonl SHA256 `8a7c5ab16ceee0eaf843bb2174dba07decff9f9e54ee8dd2a9c80e7c41cfb1d8`。
- manifest.json SHA256 `6e4a4a1131ed12fbbd6c86becd521ca72d431dfa35045de372e57d0e16ed27b8`。

T0，cap500×27、1100×35、1500×38，合计109000只是上限。brief65–82字。执行 `python data/balanced-writing-v1/body-batch-v11/freeze_first100.py` 后重新读取实际产物，核公共7字段schema、源TSV逐字对齐、cardSHA、wholejob/input双hash、自然问题SHA/父绑定与故事证据offset，全部通过。100 whole-job正检查与5负对照通过：反思/文书误套creative、JSON/plain、强制误解纠正、游戏说明误套纯叙事经历指令均拒。六标签及640名字在教师输入和学生问题任意位置均0。

学生自然问题为作者本代理草稿，未独审；普通为短题+虚构、文书给完整字段、读后感给实际原创故事材料、游戏给核心规则与自创示例目的。actual_body_sha256=null待真实raw join，query_review_pass=false。作者不自批卡、问题或正文。root收到路径与SHA后抽查决定排现同模型常驻GPU，本代理无GPU/训练。

## 状态

200候选卡与问题已完成，真实正文结果归root另账。非作者题文同次审、跨批独立性、分区、编码/曝光、实际学生Go停止仍待门。卡/问题/派生不是新增已合格作品，training_ready=false、deployment=false。未改生产或学生训练/推理路径，未重跑无关Go/历史昂贵测试。

## 阶段二：701–800冻结与真实反馈约束

后100实际grade10/14/16/20/20/20，六类35/19/17/13/11/5，15梗概反思、5direct文书、3玩法说明。旧池读取前述1300加已冻601–700共1400。本人完成全部100卡和初检top2全文并读；22处有限before/after修订后，补读22卡及其他9张受检索结果变化影响的卡的新top2。普通物品用途、放学场景、节庆广场等共有题材保风险，未冒称语义独立。

root实际v11前100输出表明：仅给梗概却要求原文语句节奏会诱发假托；游戏示例有揭底后继续猜或线索答物不符；跨文结尾过度固定。后100新合同明确梗概不是完整原文，谈行动快慢的想象感受而非未给的精确词句；游戏示例计入约定轮数，给完整学生规则；普通收束允许动作、短对话、具体发现或保留心情。文书仍独立direct，不改旧前100输入或原成绩。这是依据实物的合同修正，不宣称单变量能力改善。

`701-800-frozen-v1/`中cards SHA `c38b5985ef6c5a312f57f56c731d60da3e19b4540825d073b3ae6716bc44449f`，jobs SHA `3761ed478ddcf0ceaa4b0998f6dc7d166578b157cd86b9f753003378218e48b9`，questions SHA `4105f0c8d4e2d813253f6d81c6342a5a95c6516d2584c31c655d60d028fa98cc`，manifest SHA `6fdeb40eefa8d03c351932638e279ef2b55da09c5005526b38fee86780e17e86`。T0，cap500×28/1100×34/1500×38，总108400仅上限。执行freeze_second100.py与落盘重读复核，100父/card/job/input/question身份、输出文件SHA、五负控、六marker和640零检通过。未有actual body，问题均未独审，bodySHA仍null。

后续801–1000另新v12计划，先100冻结交root后续100。此数据作者没有GPU调用，无新教师或学生训练。未把200卡数当200独立合格作品，registry不会覆盖root当前已有正文收据。
