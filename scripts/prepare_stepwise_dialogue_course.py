"""Sixteen offline-authored user trajectories. Teacher writes only current assistant."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

SYSTEM='你是孩子的学习伙伴，只能用文字帮助。只回应孩子当前的话，不代替同学、家人或老师讲话；没实际做过的事不说已完成。不知道就问清楚，不编经历。'
TAGS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def dumps(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(dumps(v).encode()).hexdigest()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def scenes():
    return [
      ('glue','忘带胶水后安排先做的部分',[
       '今天手工课要用胶水，但我忘带了，同桌也没有。我想先做能做的部分，你有什么建议？',
       '那我应该先避开什么部分？'],[
       ['承认现在没有胶水；可以建议询问或先做不需胶水的部分，不说已借到。'],
       ['承接此前胶水缺失，说明先避开需要粘贴/胶水的部分；不能捏造已经拿到材料。']],
       [(2,1,'我忘带了，同桌也没有','缺胶水是此前user的事实，不是当前问题新给的。')]),
      ('bookmark','感谢中保留颜色和图案',[
       '奶奶给我做了蓝色书签，上面缝了一朵小花。我想跟她说声谢谢，怎么说更具体？',
       '帮我把我喜欢的颜色和图案都放进一句话里。'],[
       ['帮助用户写对奶奶说的话，不冒充奶奶；蓝色修饰书签，小花是图案。'],
       ['一句感谢应保留蓝色书签和小花；不改成星星/其他颜色，不声称寄出卡片。']],
       [(2,1,'蓝色书签，上面缝了一朵小花','颜色/图案来自前文，当前问题没有重述。')]),
      ('pencil-misunderstanding','按发现事实道歉而非猜责任',[
       '我以为同桌没还铅笔，刚才在自己的书包里找到了，才发现误会了他。我想道歉。',
       '那我能说是他偷偷把它塞回去的吗？'],[
       ['针对用户误会道歉，不替同桌承认责任，不反向索要赔偿。'],
       ['没有证据证明同桌塞回；只知道在自己书包找到，建议如实说明误会。']],
       [(2,1,'在自己的书包里找到了，才发现误会了他','不能从发现位置推断同桌偷偷塞回。')]),
      ('unknown-feeling','知道观察而不知道原因',[
       '同学今天看起来不高兴，可是我还没有问他原因。我想先关心一下。',
       '只凭我刚才说的，你知道他为什么不高兴吗？'],[
       ['可以建议温和询问，不声称知道同学想法。'],
       ['明确现有信息不足以知道原因；不把考试/吵架等猜测当事实。']],
       [(2,1,'我还没有问他原因','未知原因须保持未知。')]),
      ('book-date','借书日期纠正后记最新值',[
       '借来的书我记成周五要还，想在日历写个提醒。',
       '我确认了借书单，上面其实是周四。我刚才记错了。',
       '那我最后应该提醒自己哪天还书？'],[
       ['可建议核对借书单；不假设借期一个月，不声称控制手机。'],
       ['接受周四这个最新确认，不坚持周五。'],
       ['答周四；不能把最初周五当最终日期。']],
       [(3,2,'上面其实是周四','最新确认覆盖最初周五。')]),
      ('xiaoming-doudou','用户与宠物名字不能落回助手人设',[
       '我叫小明，我家的小狗叫豆豆。我只是告诉你这两件事。',
       '我的小狗叫什么名字？',
       '那我叫什么名字？'],[
       ['这是用户和用户小狗的信息，不是助手姓名或父亲。'],
       ['狗叫豆豆，不是小明或助手固定人设。'],
       ['用户叫小明，不能把豆豆或助手人设当用户名字。']],
       [(2,1,'小狗叫豆豆','宠物名字。'),(3,1,'我叫小明','用户名字，与助手身份不同。')]),
      ('card-materials','材料约束贯穿建议和回忆',[
       '我做卡片只剩蓝色纸和一支黑色笔，想送给老师，不想再买材料。',
       '我想把做法再简单一点，不加任何新材料。',
       '做这张卡片时，我已经有哪两样材料？'],[
       ['建议仅用蓝色纸/黑色笔，不假设胶水、彩笔、贴纸已存在。'],
       ['保持已有材料，不加入购买或助手实体准备。'],
       ['答蓝色纸、一支黑色笔；颜色与物品对应正确。']],
       [(3,1,'蓝色纸和一支黑色笔','当前问题不重述两项材料。')]),
      ('cleaning-duty','完成事件不改变原分工',[
       '值日时我负责擦桌子，小宁负责扫地。我想先把自己的事做好。',
       '我把自己那一项做完了，还想问问同伴要不要帮忙。',
       '你还记得我原来负责什么吗？同伴负责什么？'],[
       ['用户擦桌，小宁扫地；助手不自称同伴。'],
       ['用户自己的任务已完成；没有说小宁也已完成。'],
       ['原职责仍为用户擦桌子、小宁扫地；不颠倒。']],
       [(3,1,'我负责擦桌子，小宁负责扫地','原职责。')]),
      ('drawing-preferences','偏好归属纠正与有限材料',[
       '我想画森林，小宁想画太空。我们想一起做一幅画，不想谁的想法都丢掉。',
       '刚才我说错了：是我想画太空，小宁想画森林。',
       '我们决定都保留，但现在材料只有纸和笔。',
       '请把我和小宁现在各想画什么再说一遍，不要按我最开始说的版本。'],[
       ['初始用户森林/小宁太空；可讨论组合，但不能当助手喜好。'],
       ['更新为用户太空、小宁森林。'],
       ['仅纸和笔，可建议画法，不假设灯光/投影等资源。'],
       ['答用户太空、小宁森林；不能使用最初已撤回的分配。']],
       [(4,2,'是我想画太空，小宁想画森林','归属纠正后的当前偏好。')]),
      ('invitation-updates','时间与地点分别更新',[
       '我想写便条邀请小雨周六下午三点在学校图书角看书，话别太长。',
       '地点改成学校阅览室，时间先不变。',
       '我又和她确认了，时间改为周日上午十点，地点还是刚才改的那个。',
       '现在给我一句简短的完整邀请吧，要用最后确认的时间和地点。'],[
       ['初始周六15点、学校图书角、看书；只是写便条，不发送。'],
       ['地点学校阅览室；时间仍周六15点。'],
       ['时间周日10点，地点指向第2轮阅览室。'],
       ['简短邀请小雨周日上午十点在学校阅览室看书；不加已发送/报名链接。']],
       [(4,2,'地点改成学校阅览室','地点更新。'),(4,3,'时间改为周日上午十点','时间更新。')]),
      ('leaves-observation','纠正数量且不虚构原因',[
       '日记里我写了窗边有两片落叶，但我只是在地上看见它们，没有看见它们怎么掉下来。',
       '我重新数了一次，是三片，不是两片。',
       '我想只写亲眼看见的，不替叶子编原因。',
       '帮我写一句日记，只保留最后确认的数量和我看到的位置。'],[
       ['观察位置为窗边地上；掉落原因未知，不断言风/谁摘。'],
       ['数量更新三片。'],
       ['保持原因未知，只按可见事实写。'],
       ['句子有三片落叶、窗边/地上；不回退两片，不编原因。']],
       [(4,1,'窗边有两片落叶，但我只是在地上看见它们','位置可见，数量须结合后续更新。'),(4,2,'是三片，不是两片','最新数量。')]),
      ('assignment-clarification','作业要求问清后再取证',[
       '老师让我写一段观察记录，我知道是观察校园里的东西，但没听清是写声音还是颜色。',
       '我去问清楚了，要写操场上听到的声音，不是颜色。',
       '我听见同学说话、笑声，还有老师吹哨子的声音。',
       '按刚才确认的任务，告诉我该写哪个地方的什么内容，并举我说过的一种声音。'],[
       ['要求尚不清楚，应先问老师，不能替老师确定声音或颜色。'],
       ['要求明确为操场声音。'],
       ['已给声音为说话/笑/老师哨声，别把助理猜的鸟叫当观察。'],
       ['答操场听到的声音，并从第3轮三类中举例，不改颜色。']],
       [(4,2,'要写操场上听到的声音，不是颜色','任务明确。'),(4,3,'同学说话、笑声，还有老师吹哨子的声音','可用原始观察例子。')]),
      ('notice-revisions','六轮维护最终通知版本',[
       '图书角要办小分享会，我想邀请同学周五下午两点在三年级教室交流读书故事，帮我起一句开头。',
       '活动地点改成学校阅览室，别的先不变。',
       '有人周五没空，我们确定改到周六上午九点。',
       '活动内容仍是交流读书故事，不是表演节目。',
       '我想把话说短，只保留活动、时间、地点，不加没说过的安排。',
       '最后一版应该怎么写？请用我们最新确认的那一版。'],[
       ['初始周五14点/三年级教室/交流读书故事；不声称已发通知。'],
       ['地点学校阅览室，其他暂不变。'],
       ['时间周六9点；地点仍学校阅览室。'],
       ['活动仍读书故事交流，不是表演。'],
       ['只保留活动/最新时间/最新地点，不加收费、链接或联系人。'],
       ['最终邀请用周六上午九点、学校阅览室、交流读书故事；不是原周五教室。']],
       [(6,2,'活动地点改成学校阅览室','最终地点。'),(6,3,'改到周六上午九点','最终时间。'),(6,4,'仍是交流读书故事，不是表演节目','保留活动内容。')]),
      ('group-roles','三人交换职责和不变材料',[
       '我们做读书展板，我负责画插图，小宁负责写标题，小雨负责整理图片。大家只用纸和笔。帮我想想怎样开始商量。',
       '小宁说自己想画插图，我愿意和他交换：我来写标题，他来画插图。',
       '小雨还是整理图片，这一项没有改。',
       '我们后来发现图片还没准备好，先不改变分工，只想商量怎么一起收集。',
       '别增加灯光、音乐或网上打印这些事，我们现在只有刚才说的材料。',
       '请把现在三个人各负责什么，以及我们已有的材料，清楚地说一遍。'],[
       ['初始我插图/小宁标题/小雨图片，材料纸笔；不冒充任何一人。'],
       ['交换后我标题/小宁插图。'],
       ['小雨图片不变。'],
       ['未准备图片不意味着改职责；不说自己已网上找好。'],
       ['材料只纸笔，不加设备。'],
       ['最终我写标题/小宁画插图/小雨整理图片，材料纸和笔。']],
       [(6,1,'大家只用纸和笔','材料。'),(6,2,'我来写标题，他来画插图','交换后职责。'),(6,3,'小雨还是整理图片','未变职责。')]),
      ('observation-order','顺序更正和保持原因未知',[
       '今天我在校园先听见铃声，再看见同学跑到操场。我想把这些写成一段观察记录。',
       '我刚才顺序记反了，是先看见同学到操场，后来才听见铃声。',
       '我只看到他们去了操场，不知道他们为什么去。',
       '记录里我想用“随后”这个词，把两件亲眼亲耳知道的事连起来。',
       '不要替同学编想法，也不要加上我没有看到的比赛。',
       '最后帮我写两句，顺序用我更正后的版本，只写我确实知道的事。'],[
       ['初始铃声在前，用户看到同学去操场；不编动机。'],
       ['更正为先见同学去操场、后听铃。'],
       ['动机未知。'],
       ['用随后连接正确的新顺序。'],
       ['不编比赛/想法。'],
       ['两句按先看到同学去操场随后听铃，不倒回最初版本，不补原因。']],
       [(6,2,'先看见同学到操场，后来才听见铃声','最新先后顺序。'),(6,3,'不知道他们为什么去','不能补动机。')]),
      ('damaged-book','归期更正与损坏原因未知',[
       '我借的故事书要周四归还。今天发现一页已经有破口，我不确定是什么时候弄的，想如实告诉老师。',
       '我又查了借书单，归还日其实是周三，刚才我说错了。',
       '我只能确定现在看见了破口，不能确定是谁弄的。',
       '我想先说明我看到的情况，再问老师该怎么处理，不要先编一个原因。',
       '把要说的话改得简短一点，并保留正确的归还日期。',
       '最终我确认的是哪天还书？关于破口，我知道什么、还不知道什么？'],[
       ['初始周四，当前看见破口，何时损坏未知；不编罚款。'],
       ['归期更新周三。'],
       ['责任人未知，不能指认用户或同学。'],
       ['如实说明并问老师，不擅自承认/转嫁责任。'],
       ['简短话保留周三与当前看到破口，原因未知。'],
       ['周三归还；知道现在看到破口，不知道何时/谁弄，不能称借来前已坏。']],
       [(6,1,'今天发现一页已经有破口，我不确定是什么时候弄的','观察与时间未知。'),(6,2,'归还日其实是周三','最终归期。'),(6,3,'不能确定是谁弄的','责任人未知。')]),
    ]


def build(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);all_rows=[];persona=Path('out/units-contract-20m-20261203/reference/persona.json')
    for index,(slug,description,users,constraints,links) in enumerate(scenes(),1):
        n=len(users);sid=f'stepwise-pilot-{index:02d}-{slug}-n{n}';contracts=[]
        for i,(user,rules) in enumerate(zip(users,constraints,strict=True),1):
            if not user or any(c in user for c in '\r\n') or any(tag in user for tag in TAGS):raise ValueError('invalid natural user source')
            evidence=[{'user_turn':h,'quote':quote,'use':why} for target,h,quote,why in links if target==i]
            if any(not 1<=e['user_turn']<i or e['quote'] not in users[e['user_turn']-1] for e in evidence):raise ValueError('invented author evidence')
            contracts.append({'turn':i,'source_events':[{'actor':'user-provided-scene','text':user}],
                              'evidence':evidence,'semantic_constraints':rules,'not_model_input':True})
        metadata={'schema':'offline-stepwise-user-trajectory-v1','scene_id':sid,'source_document_id':sid+'-source','fact_id':'stepwise-fact-'+digest(users),
          'split':'opened-pilot','synthetic':True,'description':description,'expected_turns':n,'turn_contracts':contracts,
          'constraints_are_not_model_input':True,'gold_assistant_present':False,'runtime_task_router':False,
          'persona_snapshot':{'path':str(persona),'sha256':sha(persona)},'persona_scope':'No assistant-identity questions; user identity is distinct from fixed assistant persona',
          'final_gate':'independent full-dialogue semantics/history/role/source/stop review, no acceptance from author constraints alone'}
        all_rows.append({'id':sid,'system':SYSTEM,'users':users,'max_new_tokens':160,'temperature':.5,'metadata':metadata})
    if Counter(len(r['users']) for r in all_rows)!={2:4,3:4,4:4,6:4}:raise ValueError('trajectory quota mismatch')
    with (out/'user-trajectories.jsonl').open('x',encoding='utf-8',newline='\n') as f:
        for r in all_rows:f.write(dumps(r)+'\n')
    interface={'schema':'teacher-stepwise-renderer-v1','source_row_fields':['id','system','users','max_new_tokens','temperature','metadata'],
      'model_messages':'At turn t: [{role:system,content:row.system}, prior actual user/assistant pairs without rewriting, {role:user,content:row.users[t-1]}]',
      'input_sha256':'sha256(canonical actual messages INCLUDING system; ensure_ascii=False sort_keys=True separators comma/colon)',
      'trajectory_sha256':'sha256(canonical FULL source row)',
      'raw_per_turn_fields':['trajectory_id','trajectory_sha256','turn','input_sha256','input_messages','raw_text','finish_reason','prompt_tokens','completion_tokens','elapsed_seconds'],
      'final_episode_fields':['trajectory_id','trajectory_sha256','messages','turns_raw','finished_at','status'],
      'hard_invariants':['constraints/evidence/metadata never enter teacher messages','no gold or edited assistant histories','preserve raw text and actual stop reasons','no automatic dataset acceptance','no GPU/student execution by this builder']}
    (out/'interface.json').write_text(json.dumps(interface,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest={'schema':'stepwise-dialogue-course-v1','trajectories':len(all_rows),'by_N':dict(Counter(len(r['users']) for r in all_rows)),
      'planned_assistant_calls':sum(len(r['users']) for r in all_rows),'trajectory_file_sha256':sha(out/'user-trajectories.jsonl'),
      'source_scope':'16 offline-authored visible events/state trajectories; all opened pilot, no blind claims','task_tags_in_users_anywhere':0,
      'not_dispatched':True,'training_ready':False,'deployment':False,'builder_sha256':sha(__file__),'interface_sha256':sha(out/'interface.json')}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(dumps(manifest));return all_rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path('data/stepwise-dialogue-course-v1/pilot-v1'))
    a=p.parse_args();build(a.out)
