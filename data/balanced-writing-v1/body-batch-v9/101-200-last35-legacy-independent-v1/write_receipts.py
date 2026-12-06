import collections,hashlib,json
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
OUT=Path(__file__).resolve().parent
SRC=ROOT/'data/balanced-writing-v1/body-batch-v9/101-200-last50-root-editor-v2/edits.actual35.candidate.jsonl'
ORIG=ROOT/'data/balanced-writing-v1/body-batch-v9/101-200-full-review-input-v1/last50.full-review.input.jsonl'
EXPECTED='74d331633fd193947baf6c0d2079fd502f6105a6ce374b4c6b02e48d7ca914a6'
ORIGSHA='46ae17b1f9ed93422b02b5737c97720f1c68b14d9cfdded507024868e7dba3ef'
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def objsha(x):return sha(canon(x).encode())

# Each note follows a complete read of source/new prose, source card, and each literal op.
NOTES={
151:('accept','买到的成品与花纹制作者已澄清，去未干泥嘴吹和内部气道判断，许可轻吹擦净收盒闭合。屏息后再吹可以先停再呼，不将先后动作判同刻不呼吸还吹。小鸟哈欠是比喻。',['那只在体验课上买到的陶土小口哨','它已经烧制成形','记得擦干净收好'],'源卡核心符合；烧制为本虚构成品的背景设定，不作任意陶泥都能吹响的普遍知识。'),
152:('accept','水做必消失改为这次可洗颜料和实际擦一笔，去额外老师姓。问双问题后当然能可指能洗净，已有擦除示范，不把它扩张为所有颜料对所有皮肤无害。脸侧胡须与猫表演、下课清洗完整。',['这次用的是可洗颜料','拿起湿巾擦掉那笔蓝痕','绝不跑到小朋友脸上乱跑'],'起初猫找鱼干，后续明确找家；写人授课情境可作表演片段，不宣称全卡每句台词已实现。'),
154:('accept','仅闭引号修，目标亭子轮廓、教师看护、交同伴与不看太阳明确。调焦同时可调整镜筒，不因同段左下口语就定焦轮必改变指向；同伴后交回归架为普通省略。好像听叶动为通感，不当望远镜放大声音。',['往左一点，再往下……”','虽然看不清里面有没有人坐着','幸好我们没抬头去看太阳'],'源卡核心符合；没有放大倍数或透视物体能力。'),
156:('accept','去未经观察的防水/拉扯变形性能，保格纹触感旧痕和收束动作。卷圆柱代折起是收法细节变体，不视为一张垫子不能卷的物理错；带子快系是此人操作描述，不认证人人无需技巧。',['将整张垫子卷成圆柱形','回想刚才铺开的样子，垫子平平整整'],'源卡折起写成卷起，需配实际收卷query，不假称卡的折法严格实现。'),
160:('accept','最后已实写听完整句并只答一次再见，松鼠回家，不仅口头承诺明天改。声音网、树洞叹息是童话情感，不将树洞困住松鼠解释为真实黏性物质。',['它耐心听松鼠说完','最后只轻轻答了一声：“再见。”','松鼠转身跳上枝头'],'源卡一次改变习惯有实际结果。'),
161:('accept','雪粒留窗外借魔镜看闭抽屉是明确魔法，没把雪送暖屋还保证不融。最后变雾是童话变形；不凭未先成水珠就判科学错，也不把透明雾气当已验证的升华成雾教程。铅笔笔尖朝上可为画面朝向，不强令躺着必须竖立。',['进去就化了','我不进去了','最后化作一缕透明的雾气'],'源卡镜见铅笔照片、雪在窗外后随风走符合；化雾与额外回形针为幻想扩展。'),
162:('accept','桌面/纸巾已改，保三粒从桌角沿软桥到盘沿、主人收食物盒的幻想目标。不将会走会说话面包屑当现实卫生推荐。',['可是桌面太滑了','那张干纸巾','放进了旁边的玻璃食物盒里'],'没有逐一写回各空盘格，只写盘沿后收盒，卡过程部分缩写，不是源全部细节通过。'),
163:('accept','去过快看不清和证书解释，保留空间、自由挑、补空和家庭来源。迅速补而不慌不忙可以动作快且从容，不硬判自相矛盾；蔬果邻居是拟人。',['特意在中间留出一块空地','动作不慌不忙','他用那双灵巧的手'],'分色、拿取空间和自然补位核心符合。'),
164:('accept','防滑、久握不疼、撞膝不疼及对一切塑料拍优越的保证已降主观握感和保持距离轻击。前面每次用力可泛指施力，末段轻击限定实际活动，不足以判必大力砸球。旁有羽毛球拍却明确区分，不是把木拍改成羽毛球拍。',['觉得比光滑的拍柄稳一些','留好彼此之间的距离，轻轻击球','确保它不会碰到旁边的羽毛球拍'],'核心符合；为用语更统一可选每次击球，不列必须科学修。'),
166:('accept','布明确悬挂、落回垂位、从布隙见远山，空间修复。风调皮、无形手、织物呼吸是比喻；静止织物指物件本非活物，不要求风中不能动。草木灰/植物气味未给染料配方，不据此认证本染布的真实化学成分。',['悬挂在横杆上','布与布之间露出了远处灰蒙蒙的山影','布又垂回原处'],'围栏边观看未跨栏，源核心符合。'),
167:('accept','棋格改交错线条，楚河汉界说明河对岸可读棋盘对边，不硬判两位隔真实江河下棋。奶奶挪半寸可为当下观察话，不宣布棋子走法；结尾胜负模糊未判谁赢。凉茶吹浮叶不等于冷热冲突。',['目光顺着木纹滑向河对岸','横竖交错的棋盘线条','盯着那几片落在“楚河汉界”上的光斑'],'源只看动作颜色声音为主，没有给具体棋局胜负或陌生人内心。'),
168:('accept','末句改无正式舞台，弟弟和玩偶观众不再被抹去。重新走地毯中央、摆玩偶排位可支持观看位置调整；猛转是力量/表演语汇，不直接等于与慢一点必矛盾。玩偶替答明确表演，无真动物说话。',['重新走到地毯中央','先让弟弟把玩偶摆成一排','这场没有正式舞台的排练'],'核心再演并弟弟答看清达成；不擅补为正式大赛。'),
171:('accept','引号规范，听声误认→看弟弟大鞋→家人请换合脚→解释声节奏闭合。端水果后抱孩子可放下盘的普通省略，不强制写每次手部交接；将来会摔是家人提醒，不当已发生伤害。',['爸爸回来了','快把那双大人的‘船’脱下来','只是节奏更稳，而且……”'],'源核心符合。'),
173:('accept','现明确同意后镜头低只留手和针线，不再拍侧脸；悄悄录之前最后问可以拍了吗已获点头，不硬判偷拍。储存在私夹仅自己看，不是公开他人影像。',['几分钟后，我轻声说：“可以拍了吗？”','她点点头','没有拍到脸'],'原卡照片变视频，礼貌同意与拍手核心保持，但后续query须依视频实际正文，不声称照片细节全部符合。'),
174:('accept','叹气和椅响区分，蝴蝶与风尘因果拆开。回原位而角度变可为同一位置改变朝向/蹲姿，非矛盾；爸爸刚要起身后又坐可为起身动作开始即停，不要求完整站起明写。',['我先听见他轻轻叹了口气，接着椅子发出一声闷响','微风吹过','我重新蹲回原位，这次角度变了'],'不钻凳底，家人坐下后让开与近地观察符合。'),
175:('accept','李姐改老板，缓慢卷门到停稳再客近，观察货架和光变完整。门上玻璃可指内层店门，不认定所有卷帘本体必须有玻璃。卷起门片仍可有落叶轻击余响，不硬判装置失灵。',['门终于升到顶端，稳稳停住','老板，还是老样子','我们站在步行街边缘的安全线后'],'无触碰运行设备；杂货店卖肉为虚构店铺经营组合，不强行用现实某店限制。'),
176:('accept','改饭煲保温出汽、站旁闻、去油锅加水话及葱推近，动作安全口径清楚。云朵、绿眼睛、棉被、夕阳是气味比喻，非物质成分。热气裹舌为通感，不当实际把舌伸进蒸汽；葱入盘可省起锅过程。',['电饭煲转入保温','我站在一旁闻了闻','这些名字不会出现在食谱里'],'三种香味和家人商量改比喻符合。'),
178:('accept','去追绿灯和混凝土门绝对隔声，现沿开放通道下去街声渐弱、出口街声重现。均匀灯光与妈妈觉得黑可相对外界亮度不同，不硬判全通道断电；停步无脚步而续走有脚步顺序可成立。',['街道声慢慢变弱','我停下脚步，侧耳细听','熟悉的市井声浪再次扑面而来'],'未进封闭工程或用回声测距。'),
179:('minor_revision','拿不准再问家人已补好，没让板自动判正误。但板子被裁成方格紧接每格都画方正，容易把完整有格子的板写成裁散格块，属载体动作措辞不清；宜明确板上画格，不扩大成物理不可能。未来想画密格仍保原样可指整体旧板与铅笔痕，不另硬判。',['板子被裁成了整齐的方格，每一个格子都画得方正有力','拿不准的地方留着问家人'],'源应为带方格的完整板和可移动卡。'),
180:('accept','改纸铺桌、玩偶放前方并画像背心上色，不误画在玩偶身上。家人提供已抱睡回忆，不是真用户私事。永远记得每夜为题字情感，不认证逐夜记忆准确。',['铺在桌上，把玩偶放在前方','沿着画像中背心的线条重新上色'],'原卡写确认记忆在画背，实际仍写画像下方的守夜人抒情题字，列源细节未全落实，不据此误报图像位置矛盾。'),
182:('accept','已明确清纸屑和清新颜料晾好，旧痕不是免清洗理由。作前无纸屑、作后有可正常落入，不因省落纸屑一步硬判生物自生。画布/纸上跳羊可为通用绘画比喻，若求术语统一可选画面；不是把围裙里的羊当真。',['我先掏出小兜里的一点纸屑','清理新沾的颜料，把围裙晾好','那些旧痕仍留在兜口'],'使用及收尾符合；没有把新污渍不洗。'),
183:('accept','材料结构绝对安全推论和化学处理猜测已删，保可见纤维、只展示不攀爬承重。爸爸报告在体验中为固定浮标练习是故事内已确认制作经历，不是凭外观认证这件样品可专业固定浮标。',['这是我们在正规体验课上亲手打的','这件样品只供展示','我们不把它拿去攀爬或承重'],'符合源限定；绳材料和感官为特定虚构物观察，不认证专业用途。'),
186:('minor_revision','翻书声词已修、姓名去掉，但替换留下同桌同伴重复称呼。音频盲听后剪短和旁白核心仍成立；图书馆清晨明说想象，不当确切录音来源。开头另捕独特声与三声目标略散，先明确统一三声，若需严格原卡再删额外目标，不必将全篇判伪造。',['同桌同伴歪着头','想象那是图书馆清晨的宁静','球落地声被剪短了一半'],'老师允许为源卡条件但正文未明说，不能反推未经允许；最终只含书页/球/铃三个。'),
187:('accept','最后明确袋递小朋友、本人空手回家，借出和归还安排一致。大块几块未固定数量，后有更多长条不构成必然凭空多块；搭后拆搭可日常省略。木屑可为地上细尘，不据一点木屑断玩具必碎裂有尖刺。',['明天放学记得还给我','我把袋子递到他手里','我空着手往家走'],'已征妈妈同意、给自由结构、一起装袋符合。'),
188:('accept','看清手而不贴面，尚未上手时不再被评价多捏三下；现在示范→轮试→引导顺。别抖开场可事先提醒，无需定孩子此前已经试做；不一定一次做好与亲手指导一致。',['不必把脸凑到面皮旁','不一定试一次就能做好','等你试着捏这个褶子时'],'成人示范与不碰蒸锅符合；不将简略花卷动作当专业工艺标准教材。'),
189:('accept','明确指而不碰玻璃，去纸绝不软不霉保证，改从折边认材质。阴影画重形成明暗对比可以成立，不把它判画光与影反向；封窗未说明密闭，温热气息也可感受语，不定隔玻璃必不闻香。',['手指没有碰到玻璃','从这道折边认出它是纸做的','我要把它记下来'],'观察与离开前画下符合；商家展示说明是虚构现场话，不当真实商家工艺。'),
190:('accept','去自造两指圈专用手势及越界论，现成人抬手示意停、看孩子鞋带、向家长点头、再放行，孩子没指挥交通。轻如羽毛是动作修辞，不是规定微小手势在所有车流都有效的规则教学。',['同时抬起手，示意司机师傅先停一停','孩子站起身','向刚才让路的几位家长，郑重地点了点头'],'源散场引导核心符合，不提供法律交通信号标准结论。'),
191:('accept','墨迹替格子、先问妈妈、成人帮裁已补。上周画与五岁题字不据读者grade倒推出时间矛盾，角色可能年龄不同，当前源没给。末句本背藏夏天可指这段创作记忆，不强令画还物理附着原本。',['一行行墨迹还没干透','我先问妈妈这样保留行不行','这是五岁时的梦'],'源先问家人保页贴画册核心符合；具体五岁为故事新增时间，未有证明与上周矛盾，后续query不偷写为已多年珍藏。'),
193:('accept','先读有趣想法再回看接续，去未核即严丝合缝结论，讨论共同微调及保合适版本成立。此前说不用我改可指不替弟弟独断改写，不禁讨论自愿微调；共同原创设定可以沿用旧发光石，不认定冒名改真实作品。',['想看看是不是都接得上','我们围坐在桌边','我们决定保留他关于“发光石头”的设定'],'家人共同原创、弟弟不同结局、查前文和协商符合。'),
194:('minor_revision','老师许可/手不再挡声音/老师确认后一起收线已补。但首轮音量大，仍只写顺时针一格、还是大就调回，不明确先减；不能凭未知旋钮假定顺时针必增，但应直接遵源说调小、仍大再调小。聚光灯与黑板可为存在感低调的夸张，不另判光学错。',['他轻轻顺时针拧了一小格','还是有点大，再调回去一点','他会先把音量调小一点，再向老师确认'],'首轮操作还需澄清先减音量；后续确认和共同收线已符合。'),
195:('accept','返回各岸和空岛印记已具体收尾，月光桥是明示魔法不认证工程承载。小岛与两岸的桥可有魔法连接形态，不拿现实桥跨模型硬拒；纸兔干爽和抖露水可为抖去露珠仍保持纸身干，不证魔法失效。',['它们已经各自回到岸边','小岛上的那片沙地空了'],'会面、夜间离去大体实现；没逐句明写桥端检查的全部步骤，按实际问法成文。'),
196:('accept','去真人姓名、找翘帽檐特征统一，拿前询问得到衣架见证、认旧弧形再拿回。衣架非原卡的主人，属于幻想保管见证的流程变体，单列而不指控盗取；小影可为影子的亲昵缩称，非额外真人身份。',['我找的是帽檐向上翘的','这件就是你昨晚挂在这里的','才轻轻伸出手'],'严格原卡问主人未实现，改成问衣架；需按实际幻想授权证词设计query，不假报全部卡细节。'),
198:('accept','现在区分未发生担心和过去遗憾，纸留桌待回看，不是仍装包却说只有今日物品。魔法重担变轻和石头搬开不作真实焦虑一句话治愈的医学结论。另小云是新姓名还是拟人云未说明，按源仅关系称呼合同宜澄清，此为合同项而非整个幻想内容失败。',['带着担心和遗憾的重量','轻轻放在书桌上，留待回来再看','小云踮着脚尖'],'过去遗憾是对原卡只未发生担心的扩展，编辑已显式承认，不能假称全是未来。小云人/云身份与不加姓名指令另列待修。'),
199:('accept','许可后才挪到墙面、晚还原位完整，去隐私宣誓式结尾后留具体见闻。窗本可移动，先离轨问主人不等于已借到墙上偷改房；墙初探身瞧少量景而借窗看清更多也可童话成立。',['得到许可后','它费力地将窗推回原位','窗已经回去了'],'魔法窗不当真实建筑改造步骤；给主人问答和归还符合。'),
200:('accept','已实写轮换、后台看一场、小睡、天亮前回来道谢再上台，不仅约定未来。星演灯塔和嗓哑是夜空剧场拟人，不是恒星随人开关的天文主张；精神百倍为口语期待不作治疗保证。',['小星星坐在幕后看完了一场','天亮前，它按约回来','再次走上了舞台'],'明确分担与回归步骤符合。'),
}
ISSUES={
179:[{'quote':'板子被裁成了整齐的方格，每一个格子都画得方正有力。','kind':'wording_grid_vs_cut_board','severity':'minor','reason':'裁成若指切散，会与带格完整板混淆；只需说明板上画格，不声称物理不可能。','suggestion_not_applied':'板子上画着整齐的方格，每一个格子都方方正正。'}],
186:[{'quote':'同桌同伴歪着头','kind':'rename_residue','severity':'minor','reason':'替换姓名后叠出重复关系称呼。','suggestion_not_applied':'同伴歪着头'}],
194:[{'quote':'他轻轻顺时针拧了一小格，又停住，侧耳听了两秒，眉头微微皱起：“还是有点大，再调回去一点。”','kind':'volume_action_direction_unclear','severity':'minor','reason':'不假定未知旋钮顺逆对应增减；源要求先调小，宜直接写调小而不是调回。','suggestion_not_applied':'他先把音量调小一格，又停住，侧耳听了两秒，眉头微微皱起：“还是有点大，再调小一点。”'}],
198:[{'quote':'小云踮着脚尖','kind':'source_character_contract_ambiguity','severity':'minor_contract_only','reason':'源卡未给小云姓名。若为人物名，违不额外起姓名；若为拟人云朵，应交代。可统一为背包的主人，不将此判幻想机制错误。','suggestion_not_applied':'用背包的主人等给定关系称呼，或另经源约定明确为拟人云角色。'}]
}

assert sha(SRC.read_bytes())==EXPECTED and sha(ORIG.read_bytes())==ORIGSHA
edits=list(map(json.loads,SRC.read_text(encoding='utf-8').splitlines()))
original={r['sequence']:r for r in map(json.loads,ORIG.read_text(encoding='utf-8').splitlines())}
assert len(edits)==35 and set(NOTES)=={r['sequence'] for r in edits}
cache={};reviews=[]
for e in edits:
 seq=e['sequence'];s=original[seq];j=s['job'];m=j['metadata'];raw=s['raw'];cur=e['source_body_raw']
 assert e['source_input_sha256']==ORIGSHA
 assert cur==s['body_raw']==raw['raw_text'] and sha(cur.encode())==e['source_body_sha256']==s['body_raw_sha256']
 assert e['parent_document_id']==m['original_work_id'] and e['grade']==m['grade'] and e['genre']==m['genre'] and e['artifact_scope']==m['artifact_scope'] and e['source_card']==m['content_brief']
 assert objsha(j)==raw['job_sha256'] and objsha({'system':j['system'],'prompt':j['prompt']})==raw['input_sha256']
 for pk,hk,identity,payload in [('source_jobs_file','source_jobs_file_sha256','id',j),('source_raw_file','source_raw_file_sha256','job_id',raw)]:
  path=ROOT/s[pk]
  if str(path) not in cache:
   assert sha(path.read_bytes())==s[hk]
   cache[str(path)]={r[identity]:r for r in map(json.loads,path.read_text(encoding='utf-8').splitlines())}
  assert cache[str(path)][j['id']]==payload
 for op in e['operations']:
  assert sha(cur.encode())==op['before_sha256'] and cur.count(op['old'])==op['count']
  cur=cur.replace(op['old'],op['new']);assert sha(cur.encode())==op['after_sha256']
 assert cur==e['body_raw'] and sha(cur.encode())==e['body_raw_sha256']
 verdict,why,quotes,card=NOTES[seq];assert all(q in cur for q in quotes)
 for issue in ISSUES.get(seq,[]):assert issue['quote'] in cur
 assert '\r' not in cur and not any(t in cur for t in ['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'])
 reviews.append({'sequence':seq,'parent_document_id':e['parent_document_id'],'title':e['title'],'grade':e['grade'],'genre':e['genre'],'artifact_scope':e['artifact_scope'],'grade_is_reader_target_not_character_age':True,'reviewer':'legacy_review AI independent of root editor; not human expert','reviewed_at':datetime.now().astimezone().isoformat(),'source_candidate_file':str(SRC.relative_to(ROOT)),'source_candidate_file_sha256':EXPECTED,'source_candidate_row_sha256':objsha(e),'source_original_input_file':str(ORIG.relative_to(ROOT)),'source_original_input_sha256':ORIGSHA,'source_original_row_sha256':objsha(s),'source_job_sha256':objsha(j),'actual_model_input_sha256':raw['input_sha256'],'original_body_sha256':e['source_body_sha256'],'reviewed_body_sha256':e['body_raw_sha256'],'source_job':j,'source_raw_record':raw,'original_body':e['source_body_raw'],'reviewed_edited_body':cur,'operations':e['operations'],'all_operations_replayed':True,'original_and_edited_and_card_job_fulltext_read':True,'root_original_verdict_not_used_as_evidence':True,'edited_content_verdict':verdict,'edited_overall_verdict':'minor_contract_clarification' if seq==198 else verdict,'reason':why,'literal_evidence':[{'quote':q,'start':cur.index(q),'end':cur.index(q)+len(q)} for q in quotes],'source_card_compliance_note':card,'issues':ISSUES.get(seq,[]),'format_issue_not_science_failure':True,'image_input_required':False,'source_text_scenario_not_visual_task':True,'reviewer_is_editor':False,'reviewer_changed_candidate':False,'independent_semantic_review_pass':verdict=='accept','independent_all_contract_review_pass':seq not in ISSUES,'training_ready':False,'deployment':False,'new_independent_work_count':0})

def write(name,rows):
 p=OUT/name
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for r in rows:f.write(canon(r)+'\n')
 return {'rows':len(rows),'sha256':sha(p.read_bytes())}
files={'reviews.actual35.jsonl':write('reviews.actual35.jsonl',reviews),'needs-followup.actual4.jsonl':write('needs-followup.actual4.jsonl',[r for r in reviews if r['issues']])}
manifest={'input_sha256':EXPECTED,'original_input_sha256':ORIGSHA,'actual_edited_parents_reviewed':35,'edited_content_counts':dict(collections.Counter(r['edited_content_verdict'] for r in reviews)),'edited_overall_counts':dict(collections.Counter(r['edited_overall_verdict'] for r in reviews)),'local_wording_sequences':[179,186,194],'contract_only_sequence':[198],'all_ops_replayed':sum(len(e['operations']) for e in edits),'source_hashes_job_input_body_all_verified':True,'files':files,'no_new_edit_candidates_created':True,'new_independent_work_count':0,'training_ready':False,'deployment':False}
with (OUT/'manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(manifest,ensure_ascii=False))
