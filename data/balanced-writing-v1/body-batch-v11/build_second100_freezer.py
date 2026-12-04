"""Create a new freezer; never alter any first-100 frozen input."""
import json,pathlib
B=pathlib.Path(__file__).parent
C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
rr=list(map(json.loads,(B/'701-800-neighbors.final-v1.actual100.jsonl').read_text(encoding='utf8').splitlines()))
edits={x['sequence']:x['reason'] for x in map(json.loads,(B/'701-800.bounded-revisions.actual22.jsonl').read_text(encoding='utf8').splitlines())}
risks={721:'沙包与飞盘同为轻抛接活动，实际材料、触感与运动方式不同；最终正文仍须检查是否只是换物改写。',751:'与旧布展倾听主题共有尊重偏好，实际是在看想象屋的门凳与屋顶，并非布展流程；保留同主题聚类风险。',756:'与本批沙包同为游戏物品观察，不据物品名判独立；正文具体盘形及接抛经过仍待去重。',761:'仍与旧未获奖画共有失落主题；新事件为弟弟询问画内生活与分享，不再沿用老师肯定后重画，最终情节聚类待审。',762:'与旧家庭周末计划同有共同安排框架；端午散步及围桌包粽的实际行动须由正文审查，卡不证明独立作品。',768:'旧徒步卡有冲快后累再慢，本卡从开始选择自定节奏；同户外主题保留，非仅改同行人。',790:'与本批749都有陪伴，749为赛前整理记录并听具体担心，790为赛后按请求慢走；最终成文若同框改写须合组。',791:'与旧走廊均热闹转静；本卡固定教室整理抽屉与签留言，不是改时间沿相同放学路线。',792:'与旧元宵社区灯景共享广场节庆主题，具体为点心分享、看月与桌边人群；不据换节名证明独立，正文须复核。',793:'与旧晒谷场共享劳动场所，旧为傍晚收谷，本为午后翻晒与棚下歇息；保留同场景风险，不机械按相似分拒绝。',795:'与旧自制书签共享物品，旧为选纸制作，本为既有书签形貌与找回阅读位置；实际正文需排除改写，不能仅按题名判独立。',797:'与旧操场听脚步共享校园拟人，但本卡目标是学会问候并次日回应，不收集众人记忆；最终幻想结构仍待正文审。'}
notes=[]
for x in rr:
    seq=x['sequence'];n=x['nearest_cards'][:2]
    reason=edits.get(seq,'全文并读本卡与所列两张近邻；保留相近普通主题，不把词面分数当情节相同或独立性证明。')
    reason+=' '+risks.get(seq,'本卡保留的具体情境以当前完整brief为准；实际正文可能收敛为旧框架，须后续按作品全文分组。')
    notes.append(dict(sequence=seq,author='Codex /root/essay_scale AI source-card author',author_read_actual_card_and_final_top2_full_briefs=True,read_top2_ids=[v['id'] for v in n],read_top2_full_briefs=[v['content_brief'] for v in n],reason=reason,independent_review=False,qualified_independent_work=False))
with (B/'701-800.author-full-neighbor-assessments.final.actual100.jsonl').open('x',encoding='utf8') as f:f.write(''.join(C(x)+'\n' for x in notes))
s=(B/'freeze_first100.py').read_text(encoding='utf8')
s=s.replace('cards.601-700.revised-final-v4.tsv','cards.701-800.revised-v1.tsv').replace('601-700-neighbors.final-v4.actual100.jsonl','701-800-neighbors.final-v1.actual100.jsonl').replace('601-700.author-full-neighbor-assessments.final.actual100.jsonl','701-800.author-full-neighbor-assessments.final.actual100.jsonl')
s=s.replace('2:13,3:17','2:14,3:16').replace('enumerate(zip(rr,audit,notes),601)','enumerate(zip(rr,audit,notes),701)')
s=s.replace("CREATIVE_SYSTEM=next(j['system'] for j in FIRST_JOBS if j['metadata']['genre']=='写人')","CREATIVE_SYSTEM=next(j['system'] for j in FIRST_JOBS if j['metadata']['genre']=='写人')+'结尾可落在动作、短对话、具体发现或仍在的心情，保持多样，不必归纳抽象道理。'")
start=s.index('READING_SYSTEM=');end=s.index('\nANGLES=',start)
reading='你是小学原创故事阅读感受范例编辑。给定材料是原创故事梗概，不是完整原文。现实叙述者是读梗概的我，材料里的孩子或动物是故事内角色。自然说明阅读对象，按本题关注推荐细节、比较行动或视角、联系生活、保留疑问、表达有据的不同意见或解释拟题，不规定先误解再反转。所谈事实以梗概为据；涉及节奏时根据快慢行动想象和感受，不断言未给出的原文词句、句长或精确引语。对人物动机的推测用个人理解表达，已发生、计划和未知结果分清。生活联想可用适龄虚构片段，现实读者不无说明地成为故事角色的朋友，不冒用真实书名、作者、章节或名句。只输出正文纯文本，可自然分段，不重复题目，不输出JSON、提纲、问答或额外讲解。正文写阅读细节和想法，不把编辑要求改写成声明；开头和收束自然多样，不必归纳温暖道理。'
s=s[:start]+'READING_SYSTEM='+repr(reading)+s[end:]
s=s.replace("'比较赶路与停留两段的目光、声音和叙述节奏。'","'根据梗概中的快慢行动想象节奏，谈自己的不同心情，不评价未给出的原文句长。'")
start=s.index('QUESTION_FOCUS=');end=s.index('\nMARKERS=',start)
focus={715:'推荐门缝这个细节，谈彼此惦记的感觉',716:'比较两个角色使用石头的不同需要',728:'分清已经完成的行动与转角后的未知',729:'联系一件适龄的虚构生活小事，谈纸上交流的快乐',745:'推荐先捡手套的动作，谈自己的感受',746:'比较两种开始行动及其条件',747:'用已有行动说明怎样理解人物，也可提出自己的不同安排',764:'谈自己更向往的愿望，也理解另一种收获',765:'谈起跑线前结束带来的期待和其他感受，不把自己的解释当作已知作者意图',766:'拟一个小题，用两个行动解释理由',767:'根据快慢行动想象节奏，谈两种心情的接续',783:'比较两人的记忆，保留拍摄者这一点未知',784:'联系一件适龄的虚构生活小事，谈继续尝试与遗憾',785:'推荐移椅这个动作，谈它和发言的联系',786:'比较两次交流方式及人物的不同心情'}
s=s[:start]+'QUESTION_FOCUS='+repr(focus)+s[end:]
s=s.replace("assert '必须先误解再纠正' not in both and '可从动作' not in both","assert '必须先误解再纠正' not in both and '可从动作' not in both\n        assert '必须引用未给出的原文原句' not in both and '不是完整原文' in both")
s=s.replace('原创故事材料与本次关注：','原创故事梗概与本次关注：').replace('varied_original_story_reading_response_v2','synopsis_grounded_varied_reading_response_v3').replace('positive_situation_creative_plain_v2','positive_situation_varied_ending_plain_v3')
s=s.replace('请根据这个原创故事写一篇','请根据这个原创故事梗概写一篇').replace('故事：{story}','故事梗概：{story}')
s=s.replace('可配一轮有据小示例','可配与给定轮数一致的小示例，示例计入约定轮数；未给图样时先说明自创图上布局再举例')
start=s.index('                question={624:');end=s.index('\n                evidence=',start)
s=s[:start]+"                question=f'请为自创游戏写一份《{c[\"title\"]}》的玩法介绍范例。玩法要求：{c[\"content_brief\"]}'"+s[end:]
s=s.replace("out=BASE/'601-700-frozen-v1'","out=BASE/'701-800-frozen-v1'")
start=s.index('    paths=[');end=s.index('\n    report=',start)
s=s[:start]+"    paths=[SOURCE,POLICY_PATH,FIRST/'cards.actual100.jsonl',FIRST/'jobs.body.jsonl',BASE/'cards.701-800.authored.tsv',BASE/'701-800.bounded-revisions.actual22.jsonl',BASE/'701-800-neighbors.initial.actual100.jsonl',BASE/'701-800-neighbors.final-v1.actual100.jsonl',BASE/'701-800.author-full-neighbor-assessments.final.actual100.jsonl',BASE/'audit_second100.py',ROOT/'scripts/prepare_balanced_writing.py']"+s[end:]
s=s.replace('sequence_range=[601,700]','sequence_range=[701,800]').replace('old_card_count_indexed=1300','old_card_count_indexed=1400')
s=s.replace('Coordinator reports v10 actual100 EOS/25292 tokens and opened construction review; current97paired candidates include versions/edits and are not97 globally independent qualifying works. No97 percent success extrapolation.','Coordinator reports v11 first100 actual EOS/25143 tokens and opened full review with local edits and isolation. These are construction observations, not global independent qualification or a teacher reliability rate. New contracts address observed synopsis and game ambiguity; no single-factor quality causal claim.')
with (B/'freeze_second100.py').open('x',encoding='utf8') as f:f.write(s)
print('new helper and author records written; no prose approval')
