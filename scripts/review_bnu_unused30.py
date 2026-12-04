"""Authored first-pass full-text review, not edited bodies or a teacher queue."""
from collections import Counter
import hashlib
import json
from pathlib import Path

import prepare_bnu8119_inventory as inv

SOURCE=inv.OUT/'sample30.full.local-only.jsonl'
SOURCE_SHA='35a4079e3e545dacb0a79e3f8bd674aa417a54148181a39f55a7f224ce40bec5'
OUT=inv.ROOT/'data/balanced-writing-v1/bnu8119-sample30-initial-review-v1'

# (feasibility, scope/genre, topic, literal evidence, actual source judgment)
VERDICTS={
6680:('fragment_or_ending_scope_review','低年级体育课短记事/游戏规则片段','school_games',
 ['郑宇阳','剩下的人，做小鸡198字'],
 '两种活动和第二个游戏分工可辨，但末尾停在规则且未有句末标点，不能先叫完整高年级叙事；可按低年级短写话/片段审，需局部词句校对。郑宇阳处于同学叙事，是程序漏掉的人名风险；匿名化仅列待审，不实际替换。'),
88:('potential_faithful_local_copyedit','完整拟人童话','animal_friendship',
 ['他们一起走到山得要停下了一奥布，因为到了十字路口停了下来','给机器人到了搁浅'],
 '争路、断线、遇蛇后回来接线道歉、重归于好的事件可辨；坏词段后紧接十字路口停下的同义说明可作为校对依据，道了个歉也有没关系回应支持。须保断线行为并在原文范围内修句，不能新编救蛇技巧。拟人电线和机器人恢复不当现实动物科学结论。'),
2514:('potential_faithful_local_copyedit','完整拟人童话','animal_travel_friendship',
 ['他们在草地上他们了起来，吃完过后','找来木棍，做成了船'],
 '相遇、找食物、过河和回家主线完整，吃完过后支持前句吃了起来的局部修复。树可泛指树林，不据桃子松果并列就断言必须同一现实树；简略的童话造船不是需要新增工程教程的缺失。需字词/标点和代词校对，保原动作。'),
5017:('potential_faithful_local_copyedit','完整亲情记叙，人物视角待统一','care_elder',
 ['妈妈带我去了奶奶家','小红就扶着奶奶进屋了','向小红学习'],
 '照料奶奶与送苹果有完整结果，主要是我/小红/结尾向小红学习的叙述视角混用，需逐处明确而非假定原来全清楚。冬日菜园摘菜缺环境细节但不必断言绝无可能，也不编暖棚来救文。'),
3166:('quarantine_scope_current_course','完整末日科幻、反复杀害威胁','last_person_environment',
 ['如果我杀掉了你，你们人类就会灭绝','马上跪在地下求外星人不要杀他'],
 '来源G01保留，不能因617字调成高年级。不是外星人设定本身错，而是实际篇幅反复杀害/圈套/恳求威胁，对本低年级金标不选。改成友善外星人会重写核心冲突，不算忠实校对。'),
3239:('substantive_fact_or_reference_review','完整寻物童话，动物特征待核','feather_owner',
 ['我的羽毛是棕色的','百灵鸟这片花花绿绿羽毛是你的吗'],
 '猴子羽毛措辞及具体鸟类羽色需审，不能因为童话允许说话就把所有动物外形断言当科学合格；也不凭印象捏造百灵鸟特征。寻找、问答、归还有完整情节，可有据改明确错字，具体自然知识另核。'),
6190:('potential_faithful_local_copyedit','完整玩具拟人游记','toy_travel',
 ['他们的主人呆的提包领着小玩具门走了','有人再踩着一块板子冲浪'],
 '带玩具旅行、到多地观景和回家闭合，呆的/门/再等有局部上下文依据。地名为公共旅行景点，不自动标学生住址；不把玩具动作当真实机器人执行或额外编景点知识。'),
930:('needs_source_clarification_or_reconstruction','历险叙事，核心过渡不明','animal_adventure',
 ['不哟纪念馆害怕','没事我有办法制服他','小猴子看见一棵树，他就让蛇追它','可是小猴子的受了伤'],
 '可辨遇蛇和负伤治疗，但关键对话界限破损，声称有办法后只写引追、失踪与负伤归来，没有可唯一恢复的应对经过。可以保省略为片段另审，不能为完整解决历险任务补新搏斗/救援情节。'),
6166:('potential_faithful_local_copyedit','完整玩具拟人冒险','toy_world',
 ['小毛驴他被装在老奶奶皮包里','又过了一天，玩具们一个个跑了出来'],
 '玩具聚散和自行跑回属已给拟人设定，不只因没写变形金刚救法就断言不可能；正文原本明确它们能自己跑。开头和若干动作破句需按全文局部修，不能把反复闯商场重写成新冒险。'),
6796:('needs_source_clarification_or_reconstruction','秋日感受随笔，非单纯赞秋写景','seasons_mixed_feelings',
 ['我和小姐去玩的地方','爸爸妈妈在远大不能陪我'],
 '可悲秋天和秋天真美可为复杂感受，不仅凭正负情绪并存拒绝。但小姐/远大等具体指代地点无法唯一确定，家人段落跳接与开头所感缺桥；不替作者决定是姐姐、小姨或某商场来校对。需源澄清，重大重构另计。'),
2724:('potential_faithful_local_copyedit','完整拟人助人童话','animal_help',
 ['小蚂蚁打给了120过了一会儿，救护车来了','在我的身上设了一箭'],
 '呼救送院、收到感谢信和回国过程可辨，设/射、引号和口语句界可局部修。童话动物打电话/有医院不自动当实际工具或医学咨询，不能补止血、用药等原文没有的专业步骤。'),
203:('potential_faithful_local_copyedit','完整拟人自信成长故事，语气待审','animal_confidence',
 ['大家都风风赞臣','我一直以为我是一只优缺点的兔子','我现在成为了一只完美的兔子'],
 '进城、邀请同类移居、获得感谢和信心的主线可辨，风风赞臣等可在上下文中作字词校对。完美兔子是角色评价而非生物结论；是否适合教学自信表达须语气审，不借校对增删土地来源或换主题。'),
1235:('potential_faithful_local_copyedit','完整拟人动物旅行记','animal_travel',
 ['从此以后，他就在哪里生根发芽了','在那里过的很开心很快乐'],
 '多处景物与最后定居可辨，生根发芽可作扎根生活比喻，不硬判猴子变植物。季节景物混合不自行编跨年时间，也不把童话描述当已核农时科普；先修溜/遛、他/她、在/那里等原文可定字句。'),
381:('needs_source_clarification_or_reconstruction','变猫梦境片段，核心句意无法确定','transformation_dream',
 ['我看见了一个辆车都撞坏了的小女孩','主人是怎么爬上去的呢'],
 '梦境允许不现实，不因结尾是梦就认定所有语言都不必清楚。小女孩、撞车、主人爬电线杆和警车的关键关系没有唯一可恢复含义，不能仅校字补一套事故/救援情节。真实艺人名不作为作者私人身份或事实审查依据。'),
6440:('substantive_fact_or_reference_review','未来信件科幻框架，混入真实历史归因','future_letter_environment',
 ['我把当年第一次世界大战的原因告诉你们','他们不保护环境，乱砍伐树木，乱扔垃圾，导致沙尘暴来袭'],
 '原文把真实第一次世界大战和自造环保/外星情节连成历史归因，不能当已核史实。可以另作明确架空创编，但改大战身份/叙述边界是实质改编，不假称忠实轻校对；原已写的灭亡/再统治也需讲清。'),
1115:('potential_faithful_local_copyedit','完整动物园逃离续写故事，前接任务需重建','animal_zoo_return',
 ['猴子离开动物园后','最终，猴子回到了动物园'],
 '逃离、受饿受追、后悔、管理员与妈妈接回有闭合，不需补新结局。原题仅续写，最终query必须给文字起点或据已审正文另拟，不假装已提供原前文。狼/猴夜视比较不作科普通过；涉及动物行为的事实要求另核。'),
7049:('substantive_fact_or_reference_review','黑猫角色新编追捕故事，法律表述待审','animal_police_story',
 ['那只老鼠则会判5年，因为他犯了罪','把老鼠抓进了警察局，把他判到监狱留了5年'],
 '情节闭合，但具体法律角色和刑期不是可从上下文唯一修复的错字，也未提供可核法律来源。作为新编角色故事要清楚创编，不伪作原动画剧情或法律知识；不靠纯校对换成新司法流程。90000总金币与偷4000并不自身矛盾，不能乱改钱数。'),
2829:('potential_faithful_local_copyedit','完整王子继位童话，含信件嵌套','animal_king_choice',
 ['从它房间里开的时候','也不再让小儿子做自己不喜欢的事情了'],
 '失踪求助、来信揭露威胁、控制狐狸、儿子回国、尊重意愿有完整因果。法术友人和反派威胁是童话角色设定，区别于真实执行或密集暴力战术课程；仅修离开笔误、信件/引语边界和代词，不改结局。'),
7150:('needs_source_clarification_or_reconstruction','家乡与四季描写，局部核心句意破损','hometown_seasons',
 ['让人迷路回不了家，我们开车的人认识路，让他们费钱','仍的东西可以被捡起来人后扔到换成钱'],
 '某地县和某某实验学校是已给占位，不算真实学校地址。关于道路花费、捡东西换钱等关键句意不能唯一确定；可以保明确的四季片段另审，不为题名家乡美删除所有不喜欢的感受或虚构完整新介绍。'),
2199:('potential_faithful_local_copyedit','完整反面示范故事','traffic_bad_example',
 ['你觉得跳过来对吗','我以后再也不做这么危险的事了'],
 '父亲违规示范被交警指出是明确反面教育，不能因角色起初称好办法就当作者赞成翻隔离带。原引号大量缺失，需局部划清说话/叙述者边界，结尾代词保持原事实，不新编事故或处罚金额。'),
3761:('potential_faithful_local_copyedit','完整母亲照料记叙，开头对象待修','family_care',
 ['而不是妈妈对你的关心牵挂，是别人对你的那一丝爱心','妈妈就日夜陪伴我'],
 '主体全是妈妈，开头却称别人的爱心，需显式有据修开头而不追认原主题一直清晰。体温38.9→37.7→37的顺序自洽，病中照料本身不是临床课程；不能改药物或捏新治疗。'),
7142:('substantive_fact_or_reference_review','完整家乡介绍，材料属性与地理待核','hometown_products',
 ['虽然这种东西不能吃','亚麻籽油','大家在夏天穿上这种拖鞋脚下不会有汗','它建于2011年'],
 '一概不能吃与同列油品、穿鞋保证不出汗等需要事实审查，不由校对员编新材料机理。具体地标与2011建设信息均未外部核验；匿名县名下多个真实地标有组合定位风险，待复核，不等同已发现学生住址。'),
2933:('substantive_fact_or_reference_review','完整救旱雨景叙事，饮水含义待审','rain_drought',
 ['大家品尝了一口这甘甜的雨水','大家要用水的时候随时可以去那里取'],
 '老天听呼喊是人物感受/拟人，不机械判气象错误；但原文直接接饮雨水并以一场雨保障后续水源，作为生活示范需独立事实和适龄复核。不能擅增过滤、煮沸、剂量等原文没有的专业处理假称轻校对。'),
4606:('potential_faithful_local_copyedit','完整儿童反补习压力议论随笔','school_tutoring_pressure',
 ['早上八点去上补习班，截止到下午3点','就会出去上了7个小时的课','谁又不敢去做呢'],
 '8时到15时为7小时，可独立重算一致，不改数字。全文观点和反问收尾完整，儿童表达疲惫/想玩不作思想失败。主要修的地、慢慢/满满和双重否定等，不把批评家长的主旨换成强迫感恩。'),
2349:('privacy_and_conflict_tone_hold','完整校园回忆与反省','school_peer_conflict',
 ['刘思卓','我被迫享受“群殴”','一个体型硕大的女生'],
 '主体第一人称在同伴对话中被叫出全名，程序漏捕需隐私审；群殴/体形贬述是校园冲突和后悔叙事，不因提冲突自动拒绝，但受欺负/反省语气与适龄边界需独审。不能悄悄换角色名或把挨打写成应得。'),
3082:('potential_faithful_local_copyedit','完整末日梦境/环保寓言，语气待审','last_person_environment',
 ['我在梦中梦见了我的家属','我爱大自然，大自然也爱我们'],
 'G05的环保梦境和灵魂拟人不按现实物理硬拒，杀害威胁和恐惧语气仍应审。多处引号、最有/最后、时/是及重复末句可显式校对；不将寓言当真实环境机制知识，不新编家人复活结局。'),
4753:('substantive_fact_or_reference_review','图画启示议论兼阅读引用','independence_reflection',
 ['大家都看到了图中那个“小公主”','十四岁的乌塔','大家都知道两只小老虎的故事吧'],
 '未提供实际图片，须文字情境输入且不算图像能力。乌塔及另一故事的来源内容没有在本次核对，不能凭印象认证或捏新原文；小鸟小草独立是比喻不作科学错。严格教育/恶劣社会的泛化语气另审，不以新故事替换引用。'),
5870:('quarantine_scope_current_course','成年孝亲悲剧议论，强侮辱评价','elder_grief_duty',
 ['那时候把他上出来真应该去喂狗','一点人性都没有'],
 '不是有死亡/祭奠就自动不适龄，实际作者旁白含强侮辱、把生育当索报工具的持续指责，本小学综合伙伴课程不直接选。删改为温情感恩会改变原主旨，不能假称纯校对；可用于拒绝校对边界，不生成正向金标。'),
5713:('potential_faithful_local_copyedit','完整孝亲议论与成人故事例证，语气待审','elder_grief_duty',
 ['孝顺老人，并不在于花多少钱','应该多陪陪老人'],
 '比较给物/给钱/陪伴，以未及告别故事支持陪伴，论证和收束完整。死亡题材不自动全拒；愧疚/欠债措辞需适龄审，但不凭个人观点删全篇。只提歌名与一般感受未虚构歌词；先作字词、病句和标点校对。'),
5803:('substantive_fact_or_reference_review','完整漫画启示议论，经典引文待核','elder_grief_duty',
 ['拿了8000元','爹，这是我欠您八年的生活费','（《孝经》）说过一句话'],
 '父亲病逝后的后悔故事已完整，不自行补临床死因或改团圆。8000元与八年没有已给每月基数，不能擅算成另一金额。末《孝经》归属需独立原典核对，本轮未认证；适龄悲剧情绪与长句/指代边界另审。'),
}


def build():
    assert inv.file_sha(SOURCE)==SOURCE_SHA
    if OUT.exists():raise FileExistsError('refuse overwrite '+str(OUT))
    sources=inv.rows(SOURCE);assert len(sources)==len(VERDICTS)==30
    receipts=[]
    for x in sources:
        n=x['raw_index_zero_based'];decision,scope,topic,quotes,reason=VERDICTS[n]
        text=x['source_raw_row']['content'];evidence=[]
        for quote in quotes:
            assert quote in text,(n,quote)
            a=text.index(quote);evidence.append(dict(quote=quote,start=a,end=a+len(quote)))
        receipts.append(dict(source_document_id=x['source_document_id'],raw_index_zero_based=n,
            source_primary_sha256=inv.PRIMARY_SHA,raw_row_sha256=x['raw_row_sha256'],raw_body_sha256=x['raw_body_sha256'],
            source_title=x['source_title'],source_grade=x['source_grade'],reading_sample_band=x['reading_sample_band'],
            full_source_body=text,raw_body_characters=len(text),source_url_local_only=x['source_url_local_only'],
            initial_copyedit_feasibility=decision,actual_genre_scope=scope,topic_family=topic,
            reason=reason,literal_body_evidence=evidence,
            privacy_risks_from_full_read=x['privacy_pattern_candidates'],
            reviewed_full_source=True,initial_feasibility_review_is_not_final_body_approval=True,
            independent_of_teacher=True,reviewer='Codex legacy_review AI actual full source initial review, not human/expert certification',
            was_unused_by_legacy1939=True,opened_development_after_this_read=True,
            source_raw_not_changed=True,anonymization_performed=False,teacher_jobs_created=False,
            final_query_not_derived_or_approved=True,training_ready=False,deployment=False,local_only_do_not_upload=True))
    OUT.mkdir(parents=True)
    path=OUT/'reviews.actual30.local-only.jsonl';path.write_text(''.join(inv.dumps(x)+'\n' for x in receipts),encoding='utf8',newline='\n')
    # Preserve the initial broad-pattern false positives explicitly, without
    # overwriting the v2 observation. Each changed hit remains source-bound.
    v2={x['raw_index_zero_based']:x for x in inv.rows(inv.ROOT/'data/balanced-writing-v1/bnu8119-inventory-v2/privacy-pattern-review.local-only.jsonl')}
    v3={x['raw_index_zero_based']:x for x in inv.rows(inv.OUT/'privacy-pattern-review.local-only.jsonl')}
    triage=[]
    for n in sorted(set(v2)|set(v3)):
        before=v2.get(n,{}).get('privacy_pattern_candidates',[]);after=v3.get(n,{}).get('privacy_pattern_candidates',[])
        if before==after:continue
        row=(v3.get(n) or v2[n])
        triage.append(dict(raw_index_zero_based=n,source_document_id=row['source_document_id'],
            raw_body_sha256=row['raw_body_sha256'],before_pattern_candidates=before,after_pattern_candidates=after,
            interpretation='precision revision only; dialogue labels/generic school phrases/placeholders/于是我 are not actual identifiers; retained or newly manual flags still require context review',
            source_text_unmodified=True,confirmed_personal_identity=False,confirmed_student_address=False,
            local_only_do_not_upload=True,training_ready=False))
    triage_path=OUT/'privacy-precision-revisions.local-only.jsonl'
    triage_path.write_text(''.join(inv.dumps(x)+'\n' for x in triage),encoding='utf8',newline='\n')
    opened_path=OUT/'opened30-source-ledger.local-only.jsonl'
    opened_path.write_text(''.join(inv.dumps(dict(source_document_id=x['source_document_id'],raw_index_zero_based=x['raw_index_zero_based'],
        raw_body_sha256=x['raw_body_sha256'],reason='actual full source read in bounded30 initial audit; no longer sealed',
        was_unused_by_legacy1939=True,not_a_training_quality_pass=True))+'\n' for x in receipts),encoding='utf8',newline='\n')
    m=dict(source_sample_sha256=SOURCE_SHA,source_primary_sha256=inv.PRIMARY_SHA,
        rows=30,total_read_characters=sum(x['raw_body_characters'] for x in receipts),
        grades=dict(Counter(x['source_grade'] for x in receipts)),
        grade_bands=dict(Counter(x['source_grade']+'-'+x['reading_sample_band'] for x in receipts)),
        initial_feasibility=dict(Counter(x['initial_copyedit_feasibility'] for x in receipts)),
        topic_families=dict(Counter(x['topic_family'] for x in receipts)),
        unique_titles=len({x['source_title'] for x in receipts}),distinct_source_hashes=30,
        hash_is_not_plot_independence=True,stratified_screened_sample_not_population_quality_estimator=True,
        full8119_semantic_review_not_performed=True,
        manual_privacy_misses_in_original_screen=[6680,2349,7142],
        final_quality_approved=0,teacher_jobs_created=0,gpu_calls=0,training_ready=False,deployment=False,
        files={p.name:inv.file_sha(p) for p in (path,triage_path,opened_path)},script_sha256=inv.file_sha(Path(__file__)))
    (OUT/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    return m


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
