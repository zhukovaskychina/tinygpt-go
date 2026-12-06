# 2026-12-04 v14高年级200情境卡：分批准备

日期：2026-12-04（Asia/Shanghai）。问题：6000来源作品及3000高年级完整习作目标尚未满足；主代理当前机械账本为3392来源父、961高年级声明完整scope，均非全局语义独立认证。用户授权范围内继续准备1201–1400高年级200卡；课程essay20%等全局系数不变。

根因：供给规模不足，教师正文仍有实际角色、状态和因果缺陷，卡数量及词面唯一不能代替成文质量。未定位能一次消除全部教师错误的干预；不更换模型、worker或扩大训练。

阶段一：1201–1300

- 实际100卡，G4/5/6=25/30/45，记叙/写人/写景/状物/想象/应用文=35/19/17/13/11/5。10条原创故事梗概阅读感受、5条直接文书。没有规则介绍游戏任务。
- 复用既有普通、梗概读感、direct文书三类合同。文书读者年级不作作者身份；日期只写给定部分。普通brief集中一件事，读感材料不冒称完整原文。未修改任何旧冻结输入。
- 实际读取8份旧卡拥有文件，1900行、ID/题名加brief/brief均1900字面唯一，文件SHA保存在old-card-source-dedup.first100.actual.json。此统计不证明情节独立。
- 作者实际读全部100卡和初检top2全文，首轮15条局部替换/澄清，新近邻复读21条；其中3条仍为具体旧剧情，有限再替换，复读实际变化的3条近邻。普通相同题材不按分数自动拒绝；同家庭照料、记录与告别等框架风险保留后续实际成文合组。
- 数据文件保留初稿、15条和3条真实before/after、初/中/最终近邻、逐卡作者意见。作者不是独立正文审者。
- 冻结：data/balanced-writing-v1/body-batch-v14/1201-1300-frozen-v1/。jobs SHA1684fbd19bbb79d9fb9f2ada4d33c382ccd09ecb0d0c8d4d1334cd4ce348978c；cards SHA0ac0b7fde07cd1eaf5f41bd652853a59fbce04a1bd8e450936133fcc3832574e；questions SHAac0a49f70ab2841dff9e9e0d0f2c8d98c08f5c718d47141cf6a4e23dd5c92e17；manifest SHA3e1059337607433381d377749261092ac26ff311057a36de24732378fb569798。
- 验证：python data/balanced-writing-v1/body-batch-v14/verify-frozen-first100.py，100 whole-job身份/双hash/题目证据检查和8负对照通过；六marker与640封存名全位置零。冻结前首个构建器枚举起点遗留1101被断言拒绝，未建立输出目录；改为1201后再冻结通过，未篡改任何冻结产物。
- T0，输出cap共135400，仅上限。实际GPU调用0、学生训练0。自然问题为作者草稿，query_review_pass=false，actual_body_sha256=null，readyfalse。应与真实成文同次非作者全文审，不把卡或QA算合格新作品。

阶段二：1301–1400

- 实际又100卡，同样G4/5/6=25/30/45、六类35/19/17/13/11/5。brief61–77字，10梗概读感、5direct文书，没有规则介绍游戏。两批20读感覆盖12个关注点，不把梗概任务叫全文阅读理解。
- 实际旧索引2000行（原1900加前100冻结卡），ID/题名加brief/brief字面唯一均2000，拥有文件SHA及行数写old-card-source-dedup.second100.actual.json。全部100本卡与初top2全文已读。
- 一轮16修改（含两标题对齐，保留原稿与真实before/after）；实际变化20条近邻复读。纸蛋托仍与旧具体卡一致，另留1条后续替换为发箍，复读变化的1条近邻。共有场地、材质、日常行为不按相似分机械否定，笔记明确保留同框架风险；并未宣称17修改产生17个合格独立作品。
- 冻结目录data/balanced-writing-v1/body-batch-v14/1301-1400-frozen-v1/：jobs SHA48210d54555cc1d8974bf5a3d3c12a37fca77f82308ae8511143010e2043bac1；cards SHAffe8d1af2d71a8de7eef64d76c022a784d8d0e4cb100c598ae13c42e80e19ed6；questions SHAed07260281793975cccb4b2958fd9b9467f836c964a1437061f71648714a28c3；manifest SHA996689f8f67e308b98fbad50d5a769dfa349daa82e111970d05cfd48f4f28677。
- 验证：python data/balanced-writing-v1/body-batch-v14/verify-frozen-second100.py，100 whole-job/双hash/身份/问题证据检查、8负对照通过；六marker和640封存名全位置零。T0、cap135400仅上限。第二批auditor初版全局字符串替换曾误改前100索引路径，失败只留下空initial文件；修拥有路径后另建initial-v2，冻件引用实际100行v2，不覆盖失败记录。

合并200卡registry：data/balanced-writing-v1/body-batch-v14/cards200-registry-v1/registry.actual200.jsonl。实际G4/5/6=50/60/90、六类70/38/34/26/22/10、读感20/文书10/其余170。8份源cards/jobs/questions/manifest引用重新校验，无冻件漂移。registry不改父代理的实际正文、问题或分区账本；body_approval_count和independent_completed_work_count均null，training_ready=false。所有200问题仍须和真实正文同次独立全文审。

状态：本次200卡和问题草稿准备已完成并分批交付；正文质量与全局情节独立、split、编码曝光、Go实际停止验收仍未由卡作者认证。GPU调用0、学生训练0、课程全局配比不变。无未授权下一批生成。
