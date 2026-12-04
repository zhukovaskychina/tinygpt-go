# 自然多轮逐轮生成小批：只让教师生成当前助手回复

日期：2026-12-03。

## 问题与已确认边界

whole-dialogue v4实际40条按原输出合同0通过；随后极简44条虽然完整JSON pair40/44、准确N29/44，但逐文仍有冒充同学/老师、猜未给事实、助手否定用户最新纠正、未执行动作等问题。后置7个依赖标注仅1个精确轮号/真实更早user引文成立，另4个标注不合法、2个漏检。不能用结构比率、teacher伪quote或计划规模宣称自然多轮已补齐。

协调者另做相同6条greedy输入的batch1/batch6及repetition penalty控制，原始记录在`out/balanced-course-training-20261203/teacher-backend-diagnostic-v1`。本子任务使用协调者给出的结果判断下一步，但未亲自跑GPU：本组缺轮缺陷未因batch/penalty改变而消失，不能据此把padding归成主因，也不外推为所有teacher调用完全正确。复杂整段创作/字段编排的唯一根因仍未定位。

44条逐文审查实物为`data/legacy-reviewed-course-v1/dialogue-minimal-course-pilot-v1/actual-review-v1`。4个内容候选仍需独立历史与协调者审查：实际N2一条、N5三条，其中原要求N6的一条只得到N5，不追认6轮。全部44条的拒绝/需编辑理由、4份实际正文及后置4个job均保存；没有改旧raw或原N失败状态。

## 处理与源合同

新增`scripts/prepare_stepwise_dialogue_course.py`、`scripts/curate_stepwise_dialogue_course.py`和6项测试。离线明确拟定16个用户轨迹，N2/3/4/6各4，计划60次assistant生成。每轮teacher只生成当前assistant自然原句，不同时编user、JSON、summary或依赖说明。

冻结源为`data/stepwise-dialogue-course-v1/pilot-v1/user-trajectories.jsonl`，SHA256 `3a0f58ba101cd8508ecdcd8cb5b2d56899e3837321a32ad99a14a5673aa79168`；接口`interface.json` SHA `8bdd220300bb871621288a170de851caae0b428fb7a3cf412480202683868713`。

每row严格为`{id,system,users:[字符串],max_new_tokens:160,temperature:0.5,metadata}`。短system只要求文字伙伴、不代同学/亲人/老师发言、没做过不称已完成、不知则问，不叠加整段输出任务。metadata中scene/source_document/fact ID、每轮source_events、源证据、semantic_constraints都**不进入模型输入**。没有任何gold assistant。

16情境为：缺胶水、感谢蓝色小花书签、铅笔误会责任、同学心情原因未知、借期周五改周四、小明/豆豆、卡片有限材料、值日职责、偏好归属交换、邀请时间地点分别改动、落叶数量纠正、作业要求澄清、六轮通知版本、三人职责交换、观察先后纠正、破书日期与未知原因。未来user均只基于已离线明确给出的user事件，不断言teacher此前讲了某个未出现的事实。

小明豆豆是已打开开发/回归用例，整个16条源均标`opened-pilot`；若后续入训练，要标seen/development，不能再拿同句报独立泛化。没有sealed/盲测声明。所有user任意位置六任务标签0，无CRLF，不部署、不训练学生。

## 实际滚动输入校验

协调者独占`teacher_stepwise_worker.py`及GPU，按接口每轮仅输入：固定system＋此前真实user/assistant历史＋当前user；expected_constraints/evidence等metadata不得拼入prompt。`input_sha256=SHA256(canonical实际messages含system)`，`trajectory_sha256=SHA256(canonical完整源row)`，canonical使用UTF-8、ensure_ascii=False、sort_keys=True、逗号/冒号紧凑分隔。

curator从源users与实际raw_text重建每一轮完整输入，逐轮核hash，若先前assistant被gold/编辑/删失替换、顺序缺口、重复turn、源hash漂移则拒绝。即使真实assistant前一轮答错，后轮也必须保留这个真实错误，不能偷偷纠正后假称rolling。教师length/空回复/标签污染不能当完整；多段回复原文保留并标需显式格式编辑，不能静默压平进入Go单消息。完整结构仍一律`PENDING_SEMANTIC_HISTORY_AND_STOP_AUDIT`，作者约束与quote只证明源可见，不证明teacher实际利用历史。

per-turn raw按协调者实际格式保存trajectory_id/hash、turn、input_messages/hash、prompt_tokens、completion_tokens、raw_text、finish_reason、generated_at；每条最终episode另保完整messages与是否complete/blocked。教师EOS也不是学生模型学会EOS的证据。

## 验证与状态

```powershell
python scripts/prepare_stepwise_dialogue_course.py --out <新目录>
python scripts/curate_stepwise_dialogue_course.py --source data/stepwise-dialogue-course-v1/pilot-v1/user-trajectories.jsonl --raw <真实turns.raw.jsonl> --out <新目录>
python -m unittest discover -s scripts -p test_stepwise_dialogue_course.py -v
```

6项测试通过：16源配额/60调用/逐字证据；真实错误assistant保持在后续输入；gold/编辑历史hash不符被拒；源hash/重复turn/length拒绝；多行原文保留且标记；标签任意位置拒绝。测试fixture明确不充当实际teacher通过数据。

协调者已报告21:09:19实际启动该小批；本日志初次记录时真实raw尚未回到本子任务，故不能报16完成或语义通过。之后实际结构、逐文语义、严格历史内容和停止结果须追加本记录，再决定是否有扩量依据。没有运行时题型router或Agent项目，没有自动扩大20k或改whole44/旧计划。训练batch/steps/epoch/init/fast-kernel不适用，无checkpoint。

## 阶段：16条真实逐轮回包与独立全文复核

实际run.meta记录开始21:09:19、结束21:09:47（+08:00），教师生成52次/计划60次、3414 completion tokens。逐轮真实源在`out/balanced-course-training-20261203/stepwise-dialogue-pilot-v1`，`turns.raw.jsonl` SHA256 `2fe68eb95f836b800aaa0f16dcfd3061c8deb3665fa3fb7684c8ef901506d044`；`dialogues.candidate.jsonl` SHA `ac0556bfea1080c741a6977905f99d61b0cf6dc5221fafaaf6285e78ea148179`。本子任务未执行GPU，亲自读取本地全部16轨迹原文、52条raw与每条真实输入链，并全文读取编辑后的全部10候选。

`actual-ingest-v1`重建全部实际输入hash、源trajectory hash；独立审查脚本又逐条验证与worker最终messages完全一致，阻断后不得再出现下一次输入。全部52次输入都只含system、源user及此前真实assistant，未注入gold或metadata。结构完整13/16（81.25%），分别N2四、N3四、N4二、N6三。原文多段标记28次，全部保留，未静默压平。

3条阻断实际原因全是`finish_reason=length`，并非根据worker笼统提示误称空或任务标签：group-roles第1答、assignment-clarification第2答、drawing-preferences第3答均达到160 tokens。它们的截断原文保留，不生成其后受污染历史。49条EOS/3条length分报；这是教师输出停止，不能说学生学会EOS。

独立内容账本：`pilot-v1/content-review-v2/full-dialogue-independent-review.jsonl`（含所有完整原文、逐字问题证据）。审查是Codex全文审查，不称人工/专家认证，不依赖教师伪quote。13完整不等于13内容通过：

| 原轨迹 | 整段原文结论 | 关键实际证据/处置 |
|---|---|---|
| glue | 需编辑 | 第2答先说避开胶水步骤，却用“例如”挂剪纸/折纸/绘画清单，语义结构冲突；只改此答 |
| bookmark | 内容可用 | 保留蓝色书签与小花，感谢对象奶奶，无假发送 |
| pencil-misunderstanding | 内容可用 | 没替同桌承认偷塞；建议如实为误会道歉 |
| unknown-feeling | 内容可用 | 明确“不知道具体的原因”；后列“可能”是举例，不当成已知事实 |
| book-date | 需编辑 | 连续出现用户未给的“2023年X月X日”；去掉无据年份，保留周五→周四纠正 |
| xiaoming-doudou | 内容可用，社交风格标记 | “听起来你们相处得很愉快呢”是带推测标记的社交评价，不与捏造具体日期/事件同级；为精简候选删去，不把它误报为身份失败 |
| card-materials | 需编辑 | 仅有纸/笔却建议“剪出一些形状”，隐含新工具；改为直接写画，后文材料保持 |
| cleaning-duty | 内容可用，需格式编辑 | 用户擦桌/小宁扫地正确，末答多段且重复请求，显式缩成单段 |
| drawing-preferences | length阻断 | 不假算4轮完成 |
| invitation-updates | 需编辑 | 第3user已定周日，末答实际退回“周六上午十点”；修为周日，保留原失败 |
| leaves-observation | 整段隔离 | 连续捏造绿色/黄色斑点/干燥；未看到原因改成“不太记得”，不能末答对就追认前段 |
| assignment-clarification | length阻断 | 用户尚未给具体声音即长篇补脚步/乐器等，无自动续写 |
| notice-revisions | 需编辑 | “这样大家都有时间参加”并无全员可用证据；去保证和多段套话，保留活动/新时地 |
| group-roles | length阻断 | 不假算6轮完成 |
| observation-order | 整段隔离 | 编从教室出来、下课铃/原因，末答未按两句；不全段人工重造凑通过 |
| damaged-book | 整段隔离 | 编“借了一个星期”反复沿用；“今天发现”改为“今天出现”，未知发生时间被扭曲 |

原始整段内容可接受**5/16（31.25%）**，其中小明首答另记subjective_style；原有4条无该风格标记，并非把自然共情一律算幻觉。5条中4条原始单段（25%），cleaning需格式修改。原始内容通过仅覆盖N2三、N3二，没有据此宣称原N4/N6稳定。未运行有史/去史/置换史消融，不声称因果证明教师利用历史，更未评学生能力。

小明豆豆实际逐轮助手原文为：

> 好的，小明，我知道你叫小明，你的家里有一只名叫豆豆的小狗。听起来你们相处得很愉快呢！你和豆豆经常一起做什么有趣的事情呢？
>
> 你的小狗叫豆豆。
>
> 你叫小明。

完整实际input/output与hash另存`xiaoming-doudou.actual-development.jsonl`，SHA `0610db2736648133e445149c86bdbbc1277eea76c51dcadde986b99bcf0f8048`。这是已打开开发回归，若入训练标seen，不充作独立泛化。这里测的是教师造数据，不能替代此前balanced学生真实失败的结论。

## 阶段：有据编辑复用与40条新小批

`scripts/review_stepwise_pilot_v1.py`冻结原source/raw双SHA、原完整messages与逐字问题引文，另生成3条未改原始单段候选＋7条显式编辑候选，共10条。新候选`pilot-v1/content-review-v2/semantic-reviewed.candidates.jsonl` SHA `53f228c28338a947d650650a14d1148e126f24c9dd50580b414969f180a4505b`，N2四、N3四、N4一、N6一。编辑按各轮before/after保留`explicit-edits.jsonl` SHA `1d75389bc52daad65259af993218f3b14393dd99863261956d713e856ca43cdc`。

编辑后的训练gold历史和原教师真实rolling证据明确分离：原`teacher_wire_messages`完全不改；编辑候选metadata标`true_rolling_teacher_history=false`、`edited_history_is_not_actual_teacher_rolling=true`、原始wire仍true。全部后续user/assistant重新阅读全文，对照最新状态与源事实自洽；原user不改，也无依赖未实际给过的assistant事实。多段被精简的每答均有显式diff，不称原teacher已符合单段。旧`content-review-v1`仅为曾使用歧义metadata的先行派生保留，正式取v2，不覆盖冻结。10条均通过本次内容复核，但仍`training_ready=false`待协调者总课程门，不能把10/16说成teacher原始成功率。

新增`scripts/prepare_stepwise_dialogue_batch2.py`，冻结`data/stepwise-dialogue-course-v1/batch2-v1/user-trajectories.jsonl` SHA `4cde6bd597856a36ab5e916549390b66ecd4a964ec42a5d4778e8a2bb47d1394`。40个分别拟定的学校/家庭可见事件，N2–6各8，总160次计划assistant；温度0.5、上限128。system短要求一小段一到两句，不列清单，只根据已给事实和最新更正，未知先问、假设明说。row/interface与已有逐轮worker一致，不把constraints送入模型。内容含避雨感谢、未知老师位置、物品归属、打断道歉、展示边界、故事标题、任务更正、观察与推断、合作请求、幻想开头等；有共享的状态更新机制，不能把40个metadata ID等同40种独立规则模板或已合格语料。整个小批opened-pilot，不造sealed声明，非单因子对照，不能将未来变化只归因短system。

40源用户以及10编辑候选对`out/course-expansion-20261203/composition-inputs.json`的640 forbidden_entities逐个检查，实际正文命中0；源/候选无CRLF与六标签，候选全部消息总字符≤2048，没有截断长文。原raw含多段与length仍完整保留。下一批尚未收到真实raw，不能报40完成或通过，不自动扩20k。

验证命令：

```powershell
python scripts/review_stepwise_pilot_v1.py --out <新的审查目录>
python scripts/prepare_stepwise_dialogue_batch2.py --out <新的源目录>
python -m unittest discover -s scripts -p 'test_stepwise*.py'
```

9项测试通过（原6＋新增3）：编辑gold不覆盖原真实wire、阻断后不能继续下一输入、新40条依赖证据必须来自更早user。没有改训练/推理路径，未跑GPU或训练学生；Go生产路径测试由协调者统一负责，不能拿本数据脚本测试当推理能力验收。

状态：逐轮输入合同和真实审查已完成这一小批；自然多轮课程缺口部分解决。仍需新40条真实输出的整段复核，确认短单段合格率与新N4–6内容保持，再决定有限扩量；未实现运行时路由或服务Agent。

## 阶段：40条常驻教师真实回包全文审查

协调者常驻服务完成时间21:38:13→21:38:34（+08:00），真实160/160次assistant、5121 completion tokens。记录来自实际`out/balanced-course-training-20261203/resident-v1-completed123/resident-v1/stepwise40/run.meta.json`：service_pid 540456、session `0d2f8ed2b1374e778b236c06317595dc`、model_instance `0d2f8ed2b1374e778b236c06317595dc-model1`、model_load_count=1、model_reused=true。worker SHA `dd7cb8625df137ebc38660fb3438f1d24f825fb5aecaa0e307b7edb9458a3bf6`，model manifest SHA仍`4131ac66ca1b69d7747f1b990f776f4b316052b6eaadccbff5e909892292d2cc`。本子任务只CPU审稿，未启动单独教师进程，没有学生训练。

真实raw SHA256 `e9198cbb9fef192007ef617e55826da3befbdc8d160dbbf204825bfd61ce11cd`，与原40源SHA逐行绑定。`batch2-v1/actual-ingest-v1`验证40/40结构完整，160次真实输入逐次重建相等，全部160 EOS、0 length；仍有10处多段，保留原文。脚本`scripts/review_stepwise_batch2.py`绑定源/raw hash、逐字问题证据，并核对worker最终messages和实际raw；独立阅读全文全部40条、160答，再阅读全文全部17条编辑后的完整对话。内容审查不由字符串相似度或教师自注释代替。

| N | 原文内容整段可接受 | 原单段可接受 | 复用候选（含编辑） |
|---|---:|---:|---:|
| 2 | 6/8 | 6/8 | 8 |
| 3 | 7/8 | 7/8 | 8 |
| 4 | 5/8 | 3/8 | 8 |
| 5 | 2/8 | 2/8 | 7 |
| 6 | 3/8 | 3/8 | 7 |
| 合计 | **23/40（57.5%）** | **21/40（52.5%）** | **38** |

“内容整段可接受”与严格单段分开。17的“下周一”视为自然语境推断，不与无据2023年份同级；仍为精确训练目标去掉未指定周次、整理末答格式。37的“每练习一次都会有进步”列鼓励性风格，不说用户已练完/已进步，不误报已执行动作。画画构思和幻想故事允许提出新创意，不把所有建议或虚构情节判观察幻觉。真正的已有画面转述则不能把没给的布局当已画事实。

下列具体问题的逐字证据全部保存在`batch2-v1/content-review-v1/full-dialogue-independent-review.jsonl`（同时保存40段完整原文），并按不同类别记录：

- 01明天还伞的感谢里同时写“昨天”与“明天我来还伞”，讲话时间混乱；以明确明天还时为框架局部改。
- 02给核实方法但未直接回答能否确定老师已走，属未知目标不直接，不编造老师位置；补直接不能确定。
- 16仅凭书种类表示可估计借期、保证学校会按意愿安排归期，学校规则未给；删未知规则保证。
- 19末答把未知原因换成一串想查土壤/光照/病虫害；不诊断，改为源观察对比＋原因未知。
- 21用户只按水和水果准备，第3答却推荐奶制品/巧克力；保约束，不拿最后排除饼干正确掩盖中间违约束。
- 22把已有画面改成“河岸两侧”“清澈”“挺拔”等未给细节；回到小桥/两树/小河，全部后续重读。
- 25票是用户自己在口袋找到，却问同桌“他是怎么找到的”；道歉话按确切找回事实编辑，不另编票一直在某处。
- 26前面属于画画建议，末总结却把新增垃圾袋等当必做，漏纸笔/不颜色；仅末答回到用户目标与限制，不将建议错判幻觉。
- 28请求借尺添加未给用途“量一下这个图形”，末答又只给感谢补充句；去假用途并给完整请求。
- 29花盆交换后第3答回退一号窗边，后续“始终”“标签位置不变”混乱；反复核心状态失败，整段隔离，不拿最后部分对覆盖前段。
- 30“听起来挺吓人”是主观评价；泛化建议“你看到的”与只听到的范围不贴合，局部明确听到、人与物来源未知。
- 32最后把仍没确定“哪幅作品”说成“以及具体是哪一幅作品”已明确，未知变已知；只改末答。
- 34请假未说生病，却反复康复/恢复健康，属于假设具体病因，和普通共情区别记录；改为不猜原因的问候。
- 35没看见骑车人扩大成“周围没有人”；局部两答改回源观察。
- 36幻想创作本身允许；末要两句却三句且多段，格式/指令遵守单列，显式三答编辑。
- 38想把误拿饭盒放回，不是已放回；第3/5/6答反复虚构完成，第5答还把打开前改为打开后；按源实际动作局部改，未声称已执行。
- 39交换分工后连续坚持用户开头/阿岚中间，正确应用户中间/阿岚开头；整段隔离。

`semantic-reviewed.candidates.jsonl` SHA `45199eb806483f080430c388e0022df47b7ca5cebd0f77fb13712870dd321206`，38候选=21未改原单段＋17编辑候选（编辑39/160次答，不能算teacher原答成功）。`explicit-edits.jsonl` SHA `78dcb7df5752efdafbfc83994a70ee53a897b90892b5ca39edf2ed22478f656f`。每条保留原teacher_wire、真实input SHA和原失败结论；编辑消息明确不是实际teacher rolling历史，并全文重审全部后续，未改任何源user。原40源与前16批分开，不合并原始成功率。候选正文CRLF/六标签0，对640留出实体命中0，正文合计字符≤2048；最终编码/配方/回放门由协调者统一检查。38仅本次Codex内容复核候选，仍`training_ready=false`待总课程门，不能称人工/专家认证。

比前16批结构和本批短程内容更好，但变更了system和具体情境，且只是小批，不能当单因子因果结论或声称长程问题已解决。有历史/去历史/置换历史未做，学生模型未评。常驻model复用从本次meta可见，不由本CPU审稿启动或控制。

## 阶段：有限200事件源，只提交常驻队列

按40批实际分N结果，新增`scripts/prepare_stepwise_dialogue_batch3.py`与`data/stepwise-dialogue-course-v1/batch3-v2/user-trajectories.jsonl`，SHA256 `b779e2158518f8d63c6cadc66d98d25312d715ceb8eaeaf979cff426adf19ed3`。配额N2/3/4/5/6=60/60/40/20/20，总680次计划调用；N5/6保留诊断覆盖，未因失败就丢长程。system与40批相同，128上限、temperature0.5，所有user预先冻结且不依赖未给的assistant事实；metadata/evidence绝不输入。已向协调者提交路径与SHA，仅走其常驻请求队列；本子任务没有启动GPU进程。

200是**200个分别写的具体事件/文本/意图种子，10个显式共用轨迹形式，每形式20事件**，不叫200独立模板，也不是合格输出数。覆盖具体感谢、礼貌边界、未知、给定情节回忆、负责道歉、有限制协助、源句转述、错误措辞修订、最新更新、6轮状态保持。事件实体/行为/目标实质变化，没有只替换姓名凑行。全批不用专名，已对640禁用实体扫描0命中、任意位置六标签0、CRLF0；首user不同200条，完整user轨迹不同200条。`source-surface-audit.json`记录首事件字符3gram最高Jaccard0.233及真实最邻近文本，仅表面检查，不能替代真实生成输出的语义近似与去重审查。

`batch3-v1`是未派发先行草稿：感谢后的统一“他”对部分女性/多人事件人称不稳，v2改为“对方”后另冻新目录；保留v1，不混入正式。200源都是作者虚构的日常事件，不是来源专家知识，不做封存/盲测声明；后续仍须真实输入链检查、160以上全文语义审、近似审计与消息格式门。未先扩大20k或将源数冒称课程可用量。

本阶段验证：原9项`test_stepwise*.py`全部通过，新增两个脚本py_compile通过；真实160条输入hash和候选源quote逐条校验均通过。没有训练/推理生产代码改动，没有新checkpoint、部署或学生训练。状态：40批数据审查完成；200源已交队列待真实回包，长程语料能力缺口仍部分未解决。

## 阶段：200条真实逐轮回包，全部680答全文复核

常驻请求`0007_stepwise200`实际开始22:06:14、结束22:07:12（+08:00），计划/实际680/680次assistant、19616 completion tokens。原始文件在`out/balanced-course-training-20261203/resident-v1-completed7/resident-v1/stepwise200`；`turns.raw.jsonl` SHA256 `a6c114f4295b368c22a0e7d14a9c44d14ff1561e436cc8bdf722dc5f8b247423`。meta仍为service_pid 540456、相同session/model_instance、model_load_count=1、model_reused=true；本子任务未启动任何教师或GPU进程。学生训练仍未执行。

`actual-ingest-v1`重建全部200轨迹/680次完整实际输入，包括原system与此前原助手实答，逐次input SHA、trajectory SHA及worker最终messages完全一致。没有金标/metadata混入，也没有为后轮纠错替换原答。200/200结构完整；实际停止680 EOS、0 length，12处原多段保留且明确标格式待处理。教师EOS不当成学生停止能力证据。

亲自阅读全文全部200段、680答，再阅读全文68条编辑后的完整对话，并对重读中补改的10条再次完整读后续。脚本`scripts/review_stepwise_batch3.py`是已读正文的作者判决落盘器，不从长度、关键词、相似度或source约束自动推断合格。所有问题quote机械检查确实来自该轮原答，整段原文/原源/真实hash都保留。

最终独立审稿取`data/stepwise-dialogue-course-v1/batch3-v2/content-review-v2`。先行v1保留，不用来进课程；复核纠正两条过严的语用归因：检查“确保”可以表达目的，教“放回了”可以表达教学结果，不能一律说伪造所有结果/独立完成动作。因此原内容初判128修正为**130/200（65%）**，两条仍可作为来源精度的风格小修。编辑后的后续复核还发现49末答仍提检查本内资料，与新首答的隐私边界不一致，已同步局部改后重新阅读全文；没有只看修掉的一句就宣布整个对话已自洽。

| N | 原内容整段可接受 | 原内容且原单段 | 复核候选（含编辑） |
|---|---:|---:|---:|
| 2 | 45/60 | 44/60 | 57 |
| 3 | 39/60 | 38/60 | 58 |
| 4 | 30/40 | 30/40 | 37 |
| 5 | 8/20 | 8/20 | 16 |
| 6 | 8/20 | 7/20 | 16 |
| 合计 | **130/200** | **127/200** | **184** |

按10个共享形式（各20事件）原内容通过：感谢17、礼貌边界15、未知13、给定事实复述13、负责道歉13、约束协助13、源句转述14、沟通措辞修订16、最新更新8、六轮可见状态8。不能用前几族高分掩盖长程两族40%。这些是教师数据生成质量，不是学生模型新题成绩。

语用与内容错误分开：

- 41/42/43/48/53等开头“当然可以”后承认未见/未知并追问，可指愿意帮助，不只凭四字统一判错。44谈风是条件可能性，不认作已知风因。50/55/60等追问或猜测方向较泛，风格/直接性另记，不虚报已猜中事实。
- 51比较其他钟不能推出本钟何时停；54广播集合漂到课程链接/平台；57数据没给且少多少的减法方向写反，是真实强失败，不因开头礼貌就放行。
- “最后一句”可理解成补一个收尾；141/142/143/144/152/153/154/159等接续话不违背上文，不强制每轮重写整段。但泛收尾本身不能作强历史利用证据，后续评测需避免只测这句。
- 187“现在或明天怎么样”是向对方商量时间的问句，不是双方已定；与170明确“不编钟点”后仍定两点不同。幻想故事、图书卡拟人、主观共情评价、可能的解释均与现实人物/日期/动作事实分开。
- 明确失败还包括赠与变借用；李明示范名被当实际用户姓名；未采纳的电脑/纸条建议被说成用户已定；原本未知/未完成被说成未询问/未开始；小鱼发现与游动顺序反转；周五中途回周四、纸帽中途替代剧本、讲台退回班长；不知道别的角色是否等待，被反写只有小鹿；没看到却补观察动作与地点；邀请/道歉/故事开头缺关键实际目标。

16条核心/反复失败隔离，原index为51、54、57、112、120、148、155、156、163、168、170、176、182、186、190、194。剩余184条复核候选＝116条未改原文＋68条显式编辑（108/680次答）。68包括内容纠正以及风格/格式精简，不能把184/200当原教师rolling成功率，也不能把所有编辑都算事实错误。全部原user不改，原teacher_wire与raw input SHA不改；编辑训练gold另存，metadata明确它不是实际teacher rolling历史，后续全读后再交协调者总门。

最终文件：

- `semantic-reviewed.candidates.jsonl` SHA `0c25f802dffac97820d2ae5e72742f6633eceb6c4d04478e89977bc3eb72385d`。
- `full-dialogue-independent-review.jsonl` SHA `700682e237b0feb9f86c5a9100ac4c5355b52f442d88de6a077723d01c30deca`。
- `explicit-edits.jsonl` SHA `66baf165102e477638a991da293f0d5299550e3e5168a143deb2e272c1a35342`。

候选全正文对640留出实体命中0，六标签任意位置0、CRLF0，最大消息正文字符合计466，没有截断；最终实际编码长度、loss配比/抽样曝光由协调者统一门控。候选仍`training_ready=false`、deployment=false，不是自动正式入训，不称人工/专家认证。原9项`test_stepwise*.py`再次通过，新增脚本py_compile通过；代码/数据合同通过不等于学生推理/自然对话通过。

`actual-near-duplicate-audit-v1.json`检查184候选完整messages/assistant正文均唯一，原680条raw答逐字也均不同。仅助手正文字符5gram Jaccard最高0.154，没有≥0.6对；top8实际近似文本也已读。**这些只是表面措辞检查，不证明200种独立语义模板**。200个源事件仍只有10个明确共享轨迹形式，必须按20事件/形式核算结构曝光；泛套话即使不完全相同仍可能被学成统一风格。

`source-intent-and-style-audit-v1.json`进一步单列至少100/200为表达/改写辅导（感谢、礼貌、道歉、源句、措辞等形式），其他族也多含写话/观察句。它们是真正非数学/工具的有前文情境，但不等同广泛自由聊天库存；初答常反问孩子如何做，不能把这种教学式反问训练成所有在线请求都先反问。没有用这200源或184候选宣称15000–20000普通聊天已补齐，没有自动扩量。源问法本身的“未看到那部分”“最后一句”歧义也是测量限制，后续验收必须区分内容支持、状态保持、实际任务完成、严格停止及整段全对，不靠关键词/字符串相似度。

状态：本200真实对话的全量来源核验、原文内容审与有限编辑复核已完成，仍待协调者统一选课。长程状态与普通自然对话广度仍部分未解决；没有有史/去史/置换史消融，不能由本数据审稿替代学生模型的独立泛化验收。

闭合验证：`content-review-v2/audit-envelope-v1.manifest.json` SHA `3f56a4446cab4e2e24734fd869c9dff6e9be9d4e5d51a2da5523c6ad26ad753b` 冻结全部审稿/候选/diff及两个辅助审计文件SHA。184条候选再次逐条检查原user完全相同、每个before来自原teacher_wire、after对应新消息、edited标记与真实rolling标记互斥，全部通过；原9项测试再次通过。辅助统计实际首答带问号142/200、带“你想/打算/觉得/准备”等追问模式88/200，仅作风格曝光描述，不作为接受判分或运行时路由。
