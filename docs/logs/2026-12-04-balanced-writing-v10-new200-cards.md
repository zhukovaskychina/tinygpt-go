# v10新200张写作情境卡

- 日期：2026-12-04。
- 问题：已有正文候选距6000独立train作品/3000高年级完整习作目标很远；旧源卡及生成合同存在相近事件复用、应用文叙述写作过程、阅读反思混入童话现实角色、编辑排除语句被抄入正文等问题。
- 原因：旧统一creative开头合同不适用文书与读后感，旧卡尾部否定约束过密；题目/年级/姓名改变不能证明事件不同。生成后的事实、时序、角色问题仍须正文审稿，不能由新合同推断已解决。
- 处理：新v10目录，旧400及正文只读。按root明确分布先编401–500，再续501–600。普通创作、原创故事阅读反思、实用文书分别使用匹配的system/user；正文写作品本身，不复述编辑规则。卡片主体采用正面情境；一般编辑排除项在metadata/system。普通虚构允许合理虚构姓名，仍扫描640封存名与真实隐私；文书严格给受众/事项/署名日期，未来query明确虚构范例或给定信息。

## 阶段一：前100卡已实际冻结

100卡grade10/13/17/20/20/20，主文类记叙35、写人19、写景17、状物13、幻想11、应用5；15条实际教学目标为reading_reflection。六类是课程主类，另标读后感子类，不声称读后感是纯叙事文。低年级短写话20、完整习作层级64、幻想11、文书5；都是目标，未生成正文，不能当完成量。brief58–78字。

逐卡与旧1100（旧700加v9真实400）和同批其余99做字符bigram TF-IDF检索，作者实际读初始top2全文，共200次；修改后新增近邻全文再读。初始与修订audit、逐卡作者理由完整保留。先作23卡内容/标题/状态修订，又对431和445二次局部换情境；原摘豆角、地图册路线、妈妈散步留言、收被、游泳换气、收音机等重复被替换。双人跳绳第一次修订仍撞旧具体情节，后改软排球声音配合。普通广场/茶园/折扇/旅票等共享题材保留相似风险，待真实正文对照，未以高分机械拒绝，也未证明独立作品。

最终使用 `data/balanced-writing-v1/body-batch-v10/401-500-frozen-v2/`：

- cards.actual100.jsonl SHA256 `cfbb26db170ea91ae1cf0c91df7a21c59e61392c34d564c504f370bfc3d8ee30`。
- jobs.body.jsonl SHA256 `94f8cf1e7c9af165c1b5202f7dfb93ed2ff63f365e4d64d36f7086241b0708e4`。
- job-input-hashes.actual100.jsonl SHA256 `ed937893bc637fe6d82b3ea54cd9f4ed0e3c9ab2bc0bd108b6092115395d4ab5`。
- nearest-audit.actual100.jsonl SHA256 `bd57cbbac3e579e2420ecf8d39de0e3931121efa89d9cdcc2e88a531e732f44e`。
- manifest.json SHA256 `8be235eb68675152756ac0d53ee3932979753b1167feec840eb8f552765fcf2d`。

T0，输出cap500×27、1100×35、1500×38，合计109000仅为上限，不是实际输出量或吞吐估计。未GPU。第一次冻结v1后发现408从雨景改理发店时子类误留weather_observation；新v2只更正place_observation及关联SHA，100份system/prompt与v1逐字一致，旧v1保留不覆盖。采用新v2送审。

## 合同与绑定验证

命令为 `python data/balanced-writing-v1/body-batch-v10/prepare_first100_v2.py --audit`、`--freeze`；已执行。100条whole-job正检查与3个负对照通过：反思误套creative system、文书误套creative system、JSON/plain冲突都被拒绝。复核公共7字段job schema、全job canonicalSHA、system/prompt inputSHA、cardSHA、manifest文件SHA与全部ID唯一；六标签与640封存名在system/prompt任意位置0。

第一次预检查因共用旧validator要求精确短语“只输出正文纯文本”而拒；统一这句纯文本格式表述后通过，没有降低检查或改共享脚本。普通创作与反思、文书的正文开头条件分别核，不再复用冲突开头。仅新数据计划辅助脚本，无生产路径修改；未重跑无关Go或历史昂贵探针。

## 当前状态与下一步

前100是作者筛查的任务卡和jobs，非独立卡审认证、非已成文、非100合格作品。主代理收到精确路径与SHA后决定抽查/排同常驻教师；本代理不启动GPU。真实正文仍需全文独审、有限有据修订及另一身份复审，最终自然query、情节合组、分区、编码/曝光和学生Go停止门均未完成。training_ready=false、deployment=false。后100计划grade10/14/16/20/20/20，使总200为20/27/33/40/40/40；主文类总70/38/34/26/22/10。

## 阶段二：501–600与最终学生自然问题草稿

后100已实际写出并冻结：grade10/14/16/20/20/20，主文类35/19/17/13/11/5，brief64–79字。与旧1200（旧700、v9的400、本次前100）加同批其余99检索，作者逐卡读初始top2完整情境共200次，修订后新近邻再读。18条阅读写法/正面表达修订及9条事件/状态修订均保原/改全文与理由。明确重复的半天请假仅改日期、等家长搬凳门卫、毛豆换豌豆、看木偶操纵者、回听自己声音已换为不同目的或行动；普通同物/同地点/同母题保留风险而非按分数自动丢弃，实际独立性仍不成立。

主代理回报前100真实生成后，发现读后感仍易统一为“翻页→先误解→重读纠正→温暖道理”。只在未冻结后100新建reading合同v2：15读后感分12种写法，包括推荐细节、比较行动/视角、联系生活、表达有据不同意见、保留疑问、评论开放结尾/叙述节奏、拟故事题及解释理由。不规定认知反转或温暖结论；原创材料和故事内角色保留，现实“我”仍是读者。已冻结前100不变。新合同只在离线造数据选模板，不改student/runtime、不加运行时路由。

后100冻结目录 `data/balanced-writing-v1/body-batch-v10/501-600-frozen-v1/`：

- cards.actual100.jsonl SHA256 `5dce2f6d68451d8c445c75590b3cc995c6be1381d4403db2a5dcb8123766b022`。
- jobs.body.jsonl SHA256 `9b98b805839b351148240338208b3016aed1d621e4aba57d2109f6ad4ea88894`。
- job-input-hashes.actual100.jsonl SHA256 `c17403eb115c7eff361c6226c7ff4baa0e25f551aa43de0e7d35c8bca38e888f`。
- nearest-audit.actual100.jsonl SHA256 `d3db36efc7442c124977a1322bb8f452b7deb3bdeade31ba780448ed8bd55ae7`。
- manifest.json SHA256 `a510bdeebf24e6a184ba15716a320d26387727bbcfcad169af0f0673481d981a`。

T0，cap500×28、1100×34、1500×38，合计108400仅为上限。100 whole-job正检查和4负对照通过：反思套creative、文书套creative、JSON/plain冲突、强塞“必须先误解再纠正”均拒绝。公共job仍7字段，cardSHA/jobSHA/inputSHA、manifest文件SHA、源卡逐字对齐、六标签/640封存名均通过。

依root新流程，同时实际写100条最终学生问题，供raw回来按parent并入同次全文题文审，避免先审文后再重读审题。普通问为短题名+文体+明确虚构，文书问带全部字段和虚构场景，读后感问带实际原创故事材料及本次读法；不带teacher system、生成参数或六标签。问题作者本代理，query_review_pass=false，actual_body_sha256=null等待真实raw按parent绑定，绝不伪造正文hash或凭句子哈希自批。

当前问题使用另新 `501-600-student-questions-v2/questions.actual100.candidate.jsonl`，SHA256 `f0b3d9bc93f1c673c6230318c0bbc1035ab72ec25aab8e76068da0f90467d801`。初版保留，v2仅23条高年级景/物普通泛问补“虚构”明确词；不改卡、jobs或正文。v2 manifest SHA256 `47243dc56f047383b713b2e529f5c27cf425860b991b41e705172b89f45f0b09`，逐条原/新问题归档SHA256 `04ca746d7522c615d8fb6ceea9b50a19fde51d83684a5ce7233c78d772444aaa`。实际100问题绑定卡SHA、问题SHA及故事材料quote offsets复核通过；仍未独审。

执行 `python data/balanced-writing-v1/body-batch-v10/audit_second100.py cards.501-600.revised-final-v1.tsv 501-600-neighbors.final.actual100.jsonl` 与 `python data/balanced-writing-v1/body-batch-v10/freeze_second100.py`，后者拒覆盖。冻结后再次独立读取实际文件重算schema/双hash/card绑定与源证据偏移，并核新200总grade20/27/33/40/40/40、genre70/38/34/26/22/10，全部相符。

新200卡索引 `cards200-registry-v1/` 只索引真实源路径及SHA/父/grade/genre/scope，不覆盖主代理已经审的前100正文与题文收据，不将它们错误归零，也不将200卡说成200个独立合格作品。主代理已回报前100实际100 EOS/25292输出tokens并继续正文/问题联合审；本索引未吸收这些正文裁决。后100已交主代理抽查决定排队，本代理无GPU。原分配本代理的root17修稿独审已由root明确转comp合并题文审，本代理取消重复复核，没有冒领已审。
