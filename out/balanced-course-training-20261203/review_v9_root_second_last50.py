import collections
import hashlib
import json
from pathlib import Path

src=Path('data/balanced-writing-v1/body-batch-v9/101-200-full-review-input-v1/last50.full-review.input.jsonl')
dst=Path('data/balanced-writing-v1/body-batch-v9/101-200-last50-root-review-v1')
# All fifty complete source cards and complete bodies were actually read in this root turn.
# M includes punctuation/style/source coverage; do not present it as a scientific failure rate.
notes={
151:('M','source_coverage,format','源是买来的成品，正文变未干且自作彩绘陶土，不凭此吹湿坯作教材；改为已烧制成品，规范闭引号。未知内部气道不编。'),
152:('M','content','颜料是水做的会像雨消失无依据；应明确本课可洗颜料，不泛指所有颜料。删额外姓氏；保留本人演示擦掉。'),
153:('A','source_coverage','原卡两木勺拟角色变孩子持勺演小戏，原卡逐项覆盖不全，但当前家庭表演有暂停与重演收束，无必然角色/状态错误；最终问题只配现有故事。木勺叮当是声音拟写。'),
154:('M','format','望远镜观察与轮流使用闭合，只需规范ASCII闭引号；听见树叶颤动是好像的比喻，不硬判穿透听觉。递给同伴后取回放好可省略常规交接。'),
155:('A','source_coverage','布片设计成小狗是开放手工造型，耳上贴纸眼睛可风格化，不能凭非写实位置就判假；缩小修剪也可配合现有材料。原卡覆盖/最终问题另核，正文未声称额外布凭空补齐。'),
156:('M','content','不知道这张垫子的防水与抗拉性能，正文却反向保证淋雨湿透/稍拉就变形，仍是无据性能断言；删该段性能猜测，留实际铺收。卷/折可为不同收法，不硬判不可能。'),
157:('A','literary','童话龙收尾巴、听完故事闭合；尾巴像云与随节奏轻晃不等于又扫书架，不作物理反例。'),
158:('A','source_coverage','墨点自愿换角色、白笔点星、共同留画完整。叙述人物由我改老画家是原卡视角偏离，最终题按实际成文；颜色与动作均明示幻想，不判真实颜料定律。'),
159:('A','literary','寄出日期与未来行程区别清楚，邮票决定记出发日并上路有收束。会说话邮票手持信/翅膀是拟人，不硬套实体手部状态。不能拿童话当现实邮政规范。'),
160:('M','format,source_coverage','两处ASCII闭引号需规范；末尾只答好就一次，原卡希望实践一次再见，可在既有告别处明确回应，不能宣称原稿已演示此项。'),
161:('M','format','魔镜看抽屉、雪粒不入暖屋是明示幻想，末尾化雾不自动当真实雪升华或融化机制；只规范闭引号。'),
162:('M','content','面包屑已缩桌角后说地板太滑，所处位置串位，改桌面；纸巾改干纸巾避免与情境收屑混淆，不把童话当卫生知识。'),
163:('M','style','标题慢慢摆盘却补水果快到看不清，可改不慌不忙；结尾没炫证书系任务否定条件机械回声，删证书，留家务动作。非严重事实失败。'),
164:('M','content','异常防滑/握多久不疼/任何塑料拍都更好/砸膝不疼等保证超出给定观察，降为本次握持与轻击感受。旁边另一支羽毛球拍不等于将木拍混成羽拍，无需硬判物品替换。'),
165:('A','literary','门洞内外明暗、前迈视野、回看墙面有空间顺序；父母同在、糖葫芦附近白汽可有日常来源，不因每个动作未说明就判错。未宣称店幌真实年代。'),
166:('M','content','布铺在地上/落回地面却遮住远山与高处猫，观察遮挡关系不清；改为悬挂晾晒，原卡挂布设定无需新编故事。色块像波浪/风像手是比喻。'),
167:('M','content','车马楚河汉界明确象棋，黑白棋格是混入别种棋盘外观；改棋盘线条与红黑棋子，河对岸可指盘中楚河，不强判真河隔开对局者。'),
168:('M','content','弟弟明确观众却结尾称没有观众，改没有正式观众席。重演的猛转是否比前次更慢未给速度，不据此硬判失败。'),
169:('A','literary','擀面杖外形/握持与使用闭合，整体光滑与侧面粗糙可区域不同；躺篮子是物件介绍的习惯性画面，不强迫每句都当前同一时点。木头吃温度显式比喻，非吸水变大。'),
170:('A','content','旧勾与周末重新商量明确区分，爸爸选两项妈妈确认，有收束。家里菜单未价格不是错误，题文总体匹配。'),
171:('M','format','拖鞋误认弟弟、换鞋与解释完整；只规范ASCII闭引号。轻快又拖沓可一快一拖，不能当硬逻辑矛盾。'),
172:('R','content','银杏常见扇形二歧脉，正文却突出中央主脉、叶缘细锯齿、独特三叉相对别叶两分等混编；多处植物事实需重构，不能只删一个品种名宣称观察正确。依据伊利诺伊大学植物学教程，异常变异非绝不可能，原文无给定标本依据。'),
173:('M','content','只拍手的协商后却摄专注侧影，需明确镜头只有手部/不拍脸，保留同意与不公开。相片转视频须最终题如实配对。'),
174:('M','content','听见爸爸叹气又说那是椅响来源混写，改两声分别；蝴蝶带风让椅灰起舞不作定量物理反证，可改风吹灰作清楚的观察。'),
175:('M','source_coverage','开门观察闭合；删额外李姓，不将杂货店兼卖肉或高处落叶声径判不可能。卷帘停后人走近符合核心要求。'),
176:('M','content','电饭煲煮好写跳闸是术语不准，且凑近蒸汽与后文往油锅加水系多余操作暗示，改保温/远处闻香，删无依据烹饪指导；主体是比喻写作不是烹饪教学。'),
177:('R','content','称后排连彩带颜色也看不清，却精确看到一人踩脚/脸笑、围绕失误成功反转，观察范围与主线冲突多处，须重写，不凭获胜结尾补原卡。'),
178:('M','content,format','通道开口却厚混凝土门瞬断车声混入封闭空间，改车声随下行变弱；规范引号。暗与均匀灯光可相对街外明亮，不硬判绝对矛盾。'),
179:('M','content','拼字板不能自动判断，不等于语言从无正确标准；删没有标准答案束缚的泛化，保动手试排/整理。将来改格与保持旧痕可同时成立。'),
180:('M','content','画卡垫在玩偶身后又绘正面位置含混，改卡纸桌上/玩偶在前；明确上色的是画像背心，防误成给旧熊实物涂改。妈妈别扔可是担心，不证明孩子真打算扔。'),
181:('R','content','倒序回忆本应纠正记混，结尾却从晚饭前讲到晚饭前、把漏缝当真实证明；橡皮早读借出也不能逻辑推出放学不能持有。核心时间推理/教训需重写。'),
182:('M','content','小兜外滴赭石又说兜里干净只有颜料且未清理直接收，修最后清理晾干；删不是盛水的奇怪对照。旧洗不掉痕不等于不需清洁。'),
183:('M','content','凭绳结外观断安全不足且必须合成纤维/没有化学处理无给定依据，删技术保证，明确本件只展示不承重。文学旧树皮与海风凉意可保留。'),
184:('R','content,source_coverage','源卡改祝福变夹别人揉弃的纸，问能否换卡却答自己处理，次日纸未交回或去向未清又称干净卡；核心同意/物件归属与原任务需重构，非改标题就通过。'),
185:('A','literary','爷爷读信停顿、回忆等待、现在留信闭合；信末盼复也可不同往返信件共有措辞，未给完整邮路不能硬推出信方向矛盾。真实身份与私事均未冒称。'),
186:('M','style,source_coverage','挑翻书声是源brief本就有的笔误，正文原样多次传播应改翻书声；删额外姓名，最终问题提供经同意校园声的虚构设置。旁白输入软件不自动等于假造声音，有合法录音或配音方式待明确。'),
187:('M','content','已说借出明日归还却最后自己提全袋回家，补把袋子递给小朋友再各回家。结构变化/几块积木无需逐零件做封闭世界算题。'),
188:('M','content','未轮我试却点评刚才多捏三下，时序错；面点不是魔术一次就能变好缺否定；位置容整脸是失当搭配。改清楚观察角度/多次练习，保示范故事。'),
189:('M','content','纸面包不会变软不会发霉是无据材质永恒保证，删成观察到折边露纸材；明确手指隔玻璃指向未触碰。不推断商家真实工艺。'),
190:('M','content,format','指中食指画圈即通用叫停车手势无给定依据，改普通举手示意待停；末尾从不指挥孩子与前面温和提醒混用，删泛化禁令。规范引号。'),
191:('M','content','格子没干透应墨迹；先说用胶带剥整页后用刀切割不清，改经家人同意帮裁保整页。五岁与上周不因目标年级5强判年龄矛盾，grade不是角色年龄。'),
192:('R','content','袋中触物与桌上同物复制没有声明，叙述直接透露最右/杯子后仍演猜出；缺口扎手又不交代安全物件，核心信息状态和谜面需重写，不能靠答对杯子验收。'),
193:('M','style','先宣称逻辑严丝合缝随即问第三章接不上，改初读觉得有趣并开始核对；可从发现不合到讨论，不把正常疑问一概判不可。'),
194:('M','content','同学负责播放却靠伸手挡住来处理过响不清，改调小并向老师确认，老师许可与收线前设备处理明确。不把吸光黑板等文学对照当科学错。'),
195:('M','style','月光桥是明示幻想，拓扑可魔法实现而非工程题；末尾不是真的路/永久工程是题设防误教条件硬串正文，改分别回岸向岛告别，保童话收束。'),
196:('M','source_coverage','自己的特征翘帽檐后描述尖帽子不清，改翘；删额外小明名字且给借问以回应。未看见物主回答不能宣布偷取，拟人衣架可说话。'),
197:('A','literary','门牌会走与无脚是明示童话；旧门称守这扇门可作守门职能，不强判第二扇凭空出现。图不精确/含猜测明确，门继续守家闭合。'),
198:('M','content','刚才没举手属已过去的反事实却一概说未发生，改担心还没发生与过去遗憾分清；纸明明放包底又说只装当日三物，改留桌上，非焦虑真实疗效证明。'),
199:('M','format,style','先问许可再借还完整明示魔法，不作真实窗拆装操作。规范引号；删突兀绝不泄密等与故事不相干教条结尾。'),
200:('M','format,source_coverage','规范引号；原卡看完一场后按约回归实际未写，只说次日准时回来，须补一次履约的童话结束，原稿不能称此项已通过。'),
}
labels={'A':'accept_original_candidate','M':'edit_required','R':'rewrite_quarantine'}
rows=[json.loads(x) for x in src.read_text(encoding='utf-8').splitlines()]
assert len(rows)==50 and len(notes)==50
dst.mkdir(exist_ok=False);out=[]
for r in rows:
    seq=r['sequence']; label,types,reason=notes[seq];m=r['job']['metadata']
    assert hashlib.sha256(r['body_raw'].encode()).hexdigest()==r['body_raw_sha256']
    out.append(dict(sequence=seq,parent_document_id=r['job']['id'],title=m['title'],grade=m['grade'],genre=m['genre'],source_card=m['content_brief'],body_raw=r['body_raw'],body_raw_sha256=r['body_raw_sha256'],source_input_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),source_raw_file_sha256=r['source_raw_file_sha256'],source_jobs_file_sha256=r['source_jobs_file_sha256'],job_sha256=r['raw']['job_sha256'],decision=labels[label],issue_types=types.split(','),reason=reason,full_body_and_source_card_read=True,reviewer='root AI independent of generator; did not write these prose',source_card_all_details_pass=None,training_ready=False,deployment=False,independent_work_count_certified=False))
p=dst/'reviews.actual50.jsonl'
with p.open('x',encoding='utf-8',newline='\n') as f:
    for r in out:f.write(json.dumps(r,ensure_ascii=False)+'\n')
summary=dict(rows=len(out),counts=dict(collections.Counter(r['decision'] for r in out)),issues_include_format_and_source_coverage=True,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),formal_training_ready=0)
(dst/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
