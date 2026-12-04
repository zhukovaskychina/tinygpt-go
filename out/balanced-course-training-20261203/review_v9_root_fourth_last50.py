import collections
import hashlib
import json
from pathlib import Path
src=Path('data/balanced-writing-v1/body-batch-v9/301-400-full-review-input-v1/last50.full-review.input.jsonl')
dst=Path('data/balanced-writing-v1/body-batch-v9/351-400-root-independent-v1')
notes={
351:('R','source_coverage','阅读反思变我与小兔实际共享胡萝卜，未写重读/理解变化框架；原任务未过。可后续明确另题幻想再全审，空纸袋后接胡萝卜不凭未写另一只手就判物理不可能。'),
352:('A','literary','手机看不清换相册调整高度、叔叔分享自去处完整；不同介质可同张照片，不以未写打印时间判假。'),
353:('A','source_coverage','比较门高、选择开放院子/座位有完整游戏结果，未凭空缩玩具。提凉棚而实际只详写矮墙/凳，遮挡细节未明示，不能声称卡全槽过，也不硬判游戏无效。'),
354:('R','source_coverage','读后感变直接与小猫赴约，源任务给朋友遮阳又变为救热球，狗/男孩持球及遮阳解烫的关系需重整；可另题童话重审，不以所有童话瞬间凉爽一概当现实物理假。'),
355:('M','source_coverage','去额外李姓名为源称谓合同小修；剩垫墙消失可指孩子坐到新位置后的视野，不硬判其他垫瞬间消失。取顶垫/铺开核心可读。'),
356:('M','source_coverage','源目标歪时先取上袋再调底，原稿先提底但可拆掉重来非物理不可能；为教清楚原任务改明确先取上袋再摆底，不把其说纯格式修。'),
357:('M','clarity','回家穿来的鞋与刚进门差绊的那双指向含混，改只说刚才摆法挡路，不凭未写脱鞋便硬判自绊绝不可能；不保摆后永不会摔的绝对口吻。'),
358:('M','source_coverage','源已给由大人确认熟/不烫再倒，稿却倒滚烫杯只说等一分钟，改成年长者确认后倒，不当一分钟即可安全的通则。关火口语不单独判电机不可能，改表达即可。'),
359:('M','content','根往上就烂与只敢在水下探一点属无据生长因果，把父亲台词与观察改为本株根/水线位置。根紧抓瓶壁/害羞可拟人，不指控现实植物有思想或根必须全部入水。'),
360:('R','content','倒读与顺读把蜂蜜从结果变原因、称不这样读大熊真的会变云，混淆事件因果与叙述顺序。核心教学链需重构，不能用童话包裹错误因果关系。'),
361:('A','literary','临时书屋入口、挂可摘牌、离开恢复原状闭合。海草叶可作挂木牌的系带，不凭未先交代每样道具就判叶变木；读书过程和收小摆设可正常省略。'),
362:('A','literary','屋主许可、白天不开灯看景、夜晚回原处，是明示童话，灯自行挪/插电不作为真实台灯操作教程。'),
363:('A','literary','呼吸/梦中小戏、靠岸/合幕完整；枕头停止明显摇不等于人体不呼吸，不引医学推断。纸岸替布岸为源覆盖偏离而非童话无效。'),
364:('M','content','开头小风指定叶、下一段小风又愣，原卡朋友指定的两个主体混合；把首句说者明确朋友。控制天气排除条件回声可收回到交付一片叶的具体结束。'),
365:('R','content','普通蜡笔被写白粉笔芯、反称铅笔越画越长，又将半截蜡笔少量涂画扩成笔色耗尽/粉末，多段物品材料与变化需要重写，不保作正确状物知识。'),
366:('R','content','源只观察裁纸垫，稿变孩子收刀且垫在下面就能保证手拿图钉不刺痛，保护对象与受力因果错，材料安全保证无据；需重构不是只去姓名。'),
367:('M','clarity','刚才提水留下的影子此刻随母脚步动，改为妈妈当前站位影子，避免过去动作被留存表述。墙未破可摸不违源不碰破墙，砖孔声不凭未知墙型判必不可能。'),
368:('A','literary','侧帘/后台到掀角看空椅有空间变化，未由孩子动设备；公开排练也可有观众，不凭通常演出流程硬判几分钟后坐满绝不可能。'),
369:('A','content','布片边收牢、翻看正反、随外部弯折微晃但未自行移位，收平完整；反复折未变形是当前这件的观察，不自动推成所有布防水/永不变形保证。'),
370:('A','literary','窗框/竹影遮挡与换坐姿清楚，光不透给定厚木板；榫卯触感/木纹包浆不当建筑年代认证，未辨竹种。'),
371:('M','clarity,source_coverage','源看空桶口反光，稿核心转成积雨水和晃水声，改回桶口晚光与搬桶轻碰。空桶可剩少量水，不据口语空字就判严格V=0，但不能称源空桶观察已完成。删未给季节依据的明日太阳必更低。'),
372:('M','clarity,style','手缝本特写却说老缝纫机，改家庭一针线缝；抽出已缝一页改翻选一页避免拆散含混。轻却分量沉是情感比喻，非质量自矛盾。删护身符/古籍等题设排除项回声。'),
373:('R','source_coverage','标题鞋视角日记，正文却整篇孩子我观察鞋，没有鞋的虚构口吻；可另题旧鞋陪伴审，不冒称已完成视角练习。抱鞋挡潮一段也须区分平日穿与当时抱。'),
374:('M','source_coverage','高处由老师挂的源任务变孩子踮脚装挂；改孩子桌面加环后老师试挂，不以读者年级断儿童身体不可能。挂钩/加环也要明确补长度而非让环凭空变细。'),
375:('A','content','正式卡交母/草图留抽屉、次日回看不同版本完整，未把两张当同张；千锤百炼是夸张，非真实修改次数保证。'),
376:('A','literary','父亲区分桌面已完成与抽屉未完成，停下等说明后再做，有具体反馈；想偷懒是虚构叙述者自述，不能当真实用户事实被代编。'),
377:('M','content','同片已拆鸟改屋又旁留失败鸟，需改为说明书鸟图；去起手飞错/末失败的判定，保持另种创作非原示例错误。几何片可自由3D摆，不擅按固定七巧板数量作硬算。'),
378:('A','literary','把摘要确实改回大概，回听后请家人确认保存完整；磁带播放器与录音笔可为转录流程，不凭多个介质就判不可能。父亲旧玩笑是虚构家庭回忆，不对真实孩子下身份结论。'),
379:('M','content,clarity','把透明亚克力保护罩说成完全挡投影的原因，需分清透明层/不透光背板；动作定格可比喻不当物理硬错，但可收回到人走后墙影消散，源明确不保留旧动作。'),
380:('M','clarity,source_coverage','手指刚要触盆水先哗开改轻碰后细波；大人在客厅把余水倒成地上一滩改端去水池倒，不指控已有滑倒/伤害。空托盘可有薄残水，不能硬要求每句空字都为数学0。'),
381:('A','literary','纸架/压角/翻页声收束，无真实报纸标题日期。晚报为报刊类别，部分可晨发；不能仅清晨看到晚报就断发布时间必错，不对未命名真实报社另建事实。'),
382:('M','format,clarity','规范闭引号，将只写跳读者一定全空白的普遍说法收窄本段具体动作需要；同意帮看稿而非小组听读为源任务差异，实际同意不等喜欢的主题仍成立。'),
383:('A','literary','师傅先给后排空隙再举小样/确认看清，完整写人。竹条亦可泛称木料、削条再编为合理工艺阶段，不凭没有每步讲全就判道具变换。'),
384:('M','content','已给小表弟装菜的盘又称空盘收回，需删错误回收/明确表弟持盘。原够不到远菜靠空盘本身不能解决，补挪近自己夹的给定意愿实现步骤，非代决定食量。'),
385:('M','content,clarity','源自画路线图变和真实导航争左右却无证据判右正确，改是给玩偶自设图的意图，哥哥另纸示意、我依意图改，不教凭画简图推翻导航。'),
386:('M','content','我问母是否外婆对面，她却说记错我正对面，问答不成纠正；明确原图画邻座再问她确认对面。铅笔墨迹可通称但改笔痕更清楚，不判文学不能用墨字。'),
387:('M','clarity','那是她最舍不得动的手因后接每句台词，受事错指，改最不舍删的一段话。纸偶肚子瘪可表演/折纸表达，不假定固定画面完全不可动。'),
388:('M','content','等待问家事却附无据生姜驱寒预防肚痛的保健保证，改爸爸个人调味习惯；不就这篇虚构作文做临床诊断或新增医疗合规门。'),
389:('A','content','传闻先记待核、问有限同学、仍未代表全校，完整不确定性。纸问题栏可写粉笔，未提供纸色不能判材料不可能；拿旧玩具也不证明仍每日玩。'),
390:('M','clarity,source_coverage','源同乘却父声从窗外刚下车、前后排回头对象及下车谁先含混，明确同车隔排/父先走到身边再下。删源禁加的站名；公交是否有安全带依车型不同，不强判所有公交无带。'),
391:('A','literary','外婆先留孩子说兴趣再补观察，闭合。周末可为同日稍早，刚才不必绝对跨日错；先吃橘子再决定画画可让孩子慢想，不硬译成甜度决定爱好规则。'),
392:('M','source_coverage','给定远观浪线却伸手摸同片远湿沙，改远观深浅纹理，保持安全原站位。父预测下一波泡沫可为当次观察，不推所有波浪通则。'),
393:('M','format,source_coverage','规范引号和额外姓名，明确木琴余音后沙锤已停稳；孩子原微响不等于违反物理安静概念，只为源等尾音/收乐器目标清楚。'),
394:('M','source_coverage','原先已拍漏人再补拍可另种真实情境，但要对齐本卡等齐才拍/温和照顾，去催快及事后责备，先请老师等等再拍。有人拒展示未声称已公开，不凭未写如何展示就判已违意愿。'),
395:('A','literary','魔法袋放掉大半掌声留一次，完成协商回家；心满是心理修辞，不把它当现实声能密封机制。'),
396:('A','literary','月光片为魔法/纸上艺术隐喻，朋友问发光后明确非真碎月/非自发光，不拿幻想作天文知识；不强迫所有层级为物理原子实体。'),
397:('M','format,clarity','两ASCII开引号规范，旧页入纪念册后新一天页明确写新页，免同名指代分身。明天变昨天可省我这一天的主语，雪花标本可纸剪或童话，不硬造温度失败。'),
398:('M','source_coverage','第二居民只笑而未明示接受便染色，给本题愿意参与目标补点头答应；天黑前恢复的约定改清楚，早于明日截止本身不是迟延矛盾。虚构姓氏不称真实隐私泄露。'),
399:('A','literary','灯塔主灯保持，副灯纸偶戏、收幕闭合；背海面也可能有绕礁风浪，不套唯一海岸方位；提线/芦苇杆可为悬线杖，纸团造影是幻想表演，非机械工程精度证据。'),
400:('M','clarity','明天需整理书本与作业不能拖明天口吻混淆任务，改未来已有约定；今天只借给十分钟改今天留十分钟，确保不挪未来时间而分步完成。钟/怀表可同物通称，不判无端换物。'),
}
labels={'A':'accept_original_candidate','M':'edit_required','R':'rewrite_quarantine'}
rows=[json.loads(x) for x in src.read_text(encoding='utf-8').splitlines()];assert len(rows)==len(notes)==50
out=[]
for r in rows:
    seq=r['sequence'];k,types,reason=notes[seq];m=r['job']['metadata'];assert hashlib.sha256(r['body_raw'].encode()).hexdigest()==r['body_raw_sha256']
    out.append(dict(sequence=seq,parent_document_id=r['job']['id'],title=m['title'],grade=m['grade'],genre=m['genre'],artifact_scope=m['artifact_scope'],source_card=m['content_brief'],body_raw=r['body_raw'],body_raw_sha256=r['body_raw_sha256'],source_input_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),source_raw_file_sha256=r['source_raw_file_sha256'],source_jobs_file_sha256=r['source_jobs_file_sha256'],job_sha256=r['raw']['job_sha256'],decision=labels[k],issue_types=types.split(','),reason=reason,full_body_and_source_card_read=True,reviewer='root AI independent of Qwen prose and source card author',source_card_all_details_pass=None,training_ready=False,deployment=False,independent_work_count_certified=False))
dst.mkdir(exist_ok=False);p=dst/'reviews.actual50.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
    for r in out:f.write(json.dumps(r,ensure_ascii=False)+'\n')
summary=dict(rows=50,counts=dict(collections.Counter(r['decision'] for r in out)),content_format_and_source_coverage_separate=True,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),formal_training_ready=0)
(dst/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))
