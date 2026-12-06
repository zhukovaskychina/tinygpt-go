# v13高年级写作200卡准备

- 日期：2026-12-04。
- 问题：root统一账本当前3209父、G4/5/6=513/477/283，其中旧1939只format保留，高年级405未获新内容/完整性全认证；新已声明完整高年级856也非本计划独立认证。6000/3000仍未满足，新供给应倾斜高年级，不能机械继续低年级40%。
- 原因：原分层写作配额与实际全来源年级缺口不一致，且新稿仍有事实/人物/状态、体裁与同情节改写风险。卡片、EOS和机械通过不是合格作品数。
- 处理：root明确授权新v13父1001–1200，G4=50/G5=60/G6=90，每100为25/30/45；六类70/38/34/26/22/10不变。只改写作内部未来覆盖，不改essay20%等综合系数、模型、已冻输入或worker，不训练。本代理只CPU，停止旧数据内容校订。

## 阶段一：1001–1100

新100实际grade25/30/45、六类35/19/17/13/11/5，10梗概阅读感受表达、5direct文书、85普通/幻想，本批没有玩法说明，不为模板槽强凑游戏。梗概目标明确非全文阅读理解，跨两批计划覆盖12关注，不以已有梗概假托原文词句。高年级目标不是100篇已合格完整习作，应用文、读感表达与其他成品按实际审定分报。

旧池逐源读取v5的300、v7的200、v8的200、v9的400、v10的200、v11的200、v12的200，共1700行，ID/title+brief/brief精确唯一均1700。文件SHA在old-card-source-dedup.actual.json。作者本人全文并读100卡与top2，29处有限before/after修订含小凳尺寸、递卡迟到题名、彩铅用短、聚会取消主语，以及芦苇/蒸笼盖/野餐垫/轮船离岸/收见闻做书等具体重复情境替换。修后读新近邻，并补2张未改但top2变化的卡。普通物品、校园、家庭、角色交流等共有主题逐卡保留风险，不以相似分硬拒，不冒称1700或新100语义独立已过。

冻结 `data/balanced-writing-v1/body-batch-v13/1001-1100-frozen-v1/`：

- cards.actual100.jsonl SHA `d15b24c6898c14fd5ebbf5a3016d4a3a0886bd30618cfc58b8d48073264e2523`。
- jobs.body.jsonl SHA `7a374be9d5fd54dfb9ce6c01ac7c7afd087dfe188d9b60c9cf72351a7a616350`。
- student-questions.actual100.candidate.jsonl SHA `bececfaa7478e3278f06c0ba7cc0015cdbba9464a14913a222248b238ab222eb`。
- manifest.json SHA `71ace99090352a53edb36ed10f032881be259cda350d5301829c97a8edcead7e`。

T0，cap1100×24/1500×71/500×5=135400仅上限，brief66–84字。运行freeze_first100.py、verify-frozen-first100.py后重读100父ID顺序、plan13、card/input/job双hash、自然Q与字面证据offset和全部输出文件SHA通过。100 whole-job正检查、7负控、六marker/640名字全位置0。游戏负控只引用旧v12冻结job作为CPU fixture，不算本批实际游戏或任何生成。学生Q作者未独审，bodySHA=null等实际raw精确join；无伪raw，不自批。

首100冻结并发送SHA后，root反馈文书作者身份与读者年级易混、年份/班号/截止无给定时被脑补。首100保持冻结，后100仅在direct合同加一句简洁区分：读者年级只用于措辞，作者身份按署名字段；日期只用已给部分。不堆防御清单，不改旧分数或宣称单变量质量改善，实际文书事实仍由正文与Q同次全文审。

## 状态

两批200卡、jobs及自然Q均已交root核查/统一现有resident；本代理没有GPU调用。未修改任何旧数据源、已冻结输入、生产模型或课程全局比例。实际全文题文、必要编辑的交叉复审、全局情节独立/分区/编码/曝光及学生Go停止均待门，training_ready=false、deployment=false。没有改训练推理代码，不重复无关Go或历史昂贵探针；准备检查通过不等于推理能力通过。

## 阶段二：1101–1200与全200卡

实际后100仍25/30/45与35/19/17/13/11/5，10梗概表达与5direct、85普通/幻想。旧池读取前述1700加已冻首100共1800，ID/title+brief/brief精确唯一均1800，sourceSHA在old-card-source-dedup.second100.actual.json。全部100新卡及初检top2全文已读，36处有限修订保留before/after：其中多为正面观察措辞，实质问题含静音时长换数字重复、回形针/夹灯/针线包/沙漏等旧整套观察替换，以及两只碗的持有/还来先后、署名顺序标题与内容对应、竹林互寄海声同旧框等。只补读28份实际发生变化的top2，其余旧文本不重复加门，也未对旧库重新全量全文审核。

后100的direct新system只多一句：读者年级只决定措辞，作者身份按题设署名；日期只写给定部分。user显式说面向小学读者的虚构范例，给定字段与已发生/拟议状态保持。不声称该输入清楚化已经实测解决模型脑补，不改首100或v12冻件，不冒单变量因果结论。

冻结目录 `1101-1200-frozen-v1/`：

- cards.actual100.jsonl SHA `0cffd9ff4d82624a77924aa4d9974add32013236cd64c16c37231f2fa0939daa`。
- jobs.body.jsonl SHA `ea1a0ec10f22df88a5e594cf297555a8057145f3d73175af056f77509269aa4f`。
- student-questions.actual100.candidate.jsonl SHA `550462505872de94a5bf0236d1eef43387419d5d32ffcabb7aed025955e2946a`。
- manifest.json SHA `a1de8bc2bb849704cd0fc95ce5bffbd049bda3abecdf46b424b71034b8407723`。

T0，cap1100×24/1500×71/500×5=135400仅上限，brief65–89字。freeze_second100.py与verify-frozen-second100.py，以及落盘输出文件SHA/实际父1101–1200顺序/plan13核验通过。100整job身份、card/input/job/QSHA、字面证据offset通过，8负控包含读者年级被强加为作者年级的冲突拒绝；六marker/640封存名全位置0。fixture只用于CPU静态合同检查，不是新生成或语义可靠性测试。

全200为G4=50/G5=60/G6=90、六类70/38/34/26/22/10；20梗概表达跨12关注，10文书，170其余普通/幻想。`cards200-registry-v1/registry.actual200.jsonl` SHA `14de21ffd3259b5c8be00ddc10a6ead3837283b28bec9aa58a064f9109a34abd`，summary SHA `c048a3b2fc1c7c282c59cb2f6105f818b08ea33248df028d4504d14eaaeeaa91`。卡only索引保留每源文件SHA、逐卡原父与教学目标，body_approval_count与independent_completed_work_count=null，避免覆写root的成品进度。高年级卡200不自动称200篇完整习作或新增合格作品。原6000/3000目标和essay20%均未改变，本代理不自行启动新批、训练或GPU。
