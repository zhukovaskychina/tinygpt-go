"""Freeze explicitly read local corrections; distinguish fix author/reviewer."""
from pathlib import Path
import json
import hashlib
from datetime import datetime

P=Path('data/balanced-writing-v1/query-body-root-local-corrections-v1')
O=Path('data/balanced-writing-v1/query-body-root-local-corrections-independent-v1')
EXPECTED={'queries6.candidate.jsonl':'74d206ddef65b992c80588ad4f1e741a1657f22bbc3030eba3203ffb1c2254ba','body324.candidate.jsonl':'718332ba654794c6f1fa8751ed38875242f30a7e883bbaea1672a9731eb1f99e','native0006-query.candidate.jsonl':'bbcb33fb6c67898ac6941eb4fb6da1cb1fd5bf58c6bba8d981dc763e39b7281a','query190.candidate.jsonl':'d57a1f7991815e5122c529f01a14e06f7c89da52a61580da25367510017446d7'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tsha(s):return hashlib.sha256(s.encode()).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def dig(v):return tsha(canon(v))
def rows(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
def save(name,v):
    with (O/name).open('x',encoding='utf8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n')
def evidence(body,quotes):
    result=[]
    for q in quotes:
        pos=body.find(q);assert pos>=0,q;result.append(dict(quote=q,start=pos,end=pos+len(q)))
    return result

def main():
    for name,s in EXPECTED.items():assert sha(P/name)==s
    O.mkdir(exist_ok=False)
    observations={12:('妈妈请我坐凳，不要求妈妈也坐；新句准确回到实际动作。',['妈妈请我坐在靠窗的小凳子上']),25:('新标题只要求调整原信封口，与量后调封口贴合，不需要重新制作整个新信封。',['调整了信封口的位置']),40:('重新摆放图书与重排书籍直接对应，不要求移动书架家具；先试排后反馈正确。',['重新排列了书籍','记录了同学们的反馈']),93:('分别说明本子角光斑和橡皮旁短影，消除两物旁皆有影的歧义。',['光斑落在本子一角','橡皮旁的影子短短的']),122:('山间小路片段与路边植物观察贴合，不强加转弯位置特写。',['路边的石块上长着青苔']),265:('从袋取出集体画保存与拿出、铺开、卷入书包动作一致，随后分类其他物品没有改变已做时态。',['将几张画纸拿出来','将那几张集体画纸卷起来，放进书包里'])}
    reports=[]
    for r in rows(P/'queries6.candidate.jsonl'):
        assert tsha(r['body'])==r['body_sha256'] and tsha(r['final_query'])==r['final_query_sha256'] and tsha(r['prior_query'])==r['prior_query_sha256']
        src=Path(r['source_candidate_file']);assert sha(src)==r['source_candidate_file_sha256']
        original=next(x for x in rows(src) if x['sequence']==r['sequence'])
        assert original['body']==r['body'] and any(v['final_query']==r['prior_query'] for v in original['query_variants'])
        explanation,quotes=observations[r['sequence']];independent=r['sequence']==265
        reports.append(dict(sequence=r['sequence'],candidate=r,candidate_row_sha256=dig(r),full_body_reread=True,semantic_fix_verified=True,reviewer_was_prior_suggested_wording_author=not independent,independent_new_wording_decision='accepted' if independent else None,review_status='independent_accepted' if independent else 'fix_verified_not_new_independent_approval',reason=explanation,evidence=evidence(r['body'],quotes),original_source_row_sha256=dig(original),body_edited=False,training_ready=False,deployment=False))
    with (O/'queries6.reviews.jsonl').open('x',encoding='utf8') as f:
        for r in reports:f.write(canon(r)+'\n')
    r=rows(P/'body324.candidate.jsonl')[0];src=Path(r['source_file']);assert sha(src)==r['source_file_sha256']
    original=next(x for x in rows(src) if x['sequence']==324)
    assert dig(original)==r['source_candidate_row_sha256'] and original['body']==r['source_body'] and tsha(r['source_body'])==r['source_body_sha256'] and tsha(r['body'])==r['body_sha256']
    assert r['source_body'].count(r['edits'][0]['before'])==1 and r['source_body'].replace(r['edits'][0]['before'],r['edits'][0]['after'])==r['body']
    assert r['new_independent_work_increment']==0
    for v in r['query_variants']:assert tsha(v['final_query'])==v['final_query_sha256']
    save('body324.full-review.json',dict(source_candidate=r,full_old_and_new_body_read=True,independent_of_editor_root=True,body_decision='accepted',title_decision='accepted',variant_decisions=dict(open_title='accepted',grounded_context='accepted'),reason='师生同一画纸的指代已一致。老师发现局部颜色优点、不给现成答案、鼓励探索到学生完成，形成完整叙事；新标题不虚加老师收藏旧作。两query均为以事写人，不把艺术感激语当科学定律。',evidence=evidence(r['body'],['你可以在这张纸上继续尝试','按照老师的建议，在这张纸上继续尝试','当我终于完成那张画时']),body_text_modified_by_reviewer=False,grade_scope_parent_unchanged=True,new_parent_increment=0,training_ready=False,deployment=False))
    r=rows(P/'native0006-query.candidate.jsonl')[0];src=Path(r['source_query_file']);assert sha(src)==r['source_query_file_sha256']
    original=next(x for x in rows(src) if x['parent_document_id']==r['parent_document_id'])
    assert original['body']==r['body'] and tsha(r['body'])==r['body_sha256'] and any(v['final_query']==r['prior_query'] for v in original['query_variants']) and tsha(r['final_query'])==r['final_query_sha256']
    save('native0006.query-review.json',dict(candidate=r,full_body_read=True,decision='accepted',independent_of_editor_root=True,reason='这词得确认、次日查词典及先查再讲便签支持遇疑问先确认，不把不确定原因强定遗忘。先确认是先于讲解，不必须当场立即查完。只审query语义，不重判人物性别/年龄或文学意象。',evidence=evidence(r['body'],['这词我得确认下','下次遇到不确定的词，记得先查再讲']),body_edited=False,training_ready=False))
    r=rows(P/'query190.candidate.jsonl')[0]
    assert tsha(r['body'])==r['body_sha256'] and tsha(r['final_query'])==r['final_query_sha256']
    save('query190.scope-and-fix-review.json',dict(candidate=r,full_body_read=True,semantic_fix_verified=True,reviewer_was_prior_suggested_wording_author=True,independent_new_wording_decision=None,review_status='fix_verified_not_new_independent_approval',reason='正文有捡到时间地点/物品/认领处和辨认办法，无落款或绝对日期。正文请求已匹配，不得倒推源通过完整规范文书门。',source_grade=1,historical_declared_artifact_scope='完整实用文书',actual_bounded_scope='招领正文',source_split='construction-isolated',formal_document_format_certified=False,count_as_formal_complete_work=False,evidence=evidence(r['body'],['今天课间在教室门边捡到一只手套','到值日桌描述颜色花纹认领']),source_text_changed=False,training_ready=False,deployment=False))
    save('summary.json',dict(finished_at=datetime.now().astimezone().isoformat(timespec='seconds'),inputs_sha256=EXPECTED,fulltext_reread_cases=9,query265_independent_decision='accepted',body324_independent_body_title_twoqueries='accepted',native0006_independent_query='accepted',five_prior_suggested_queries='semantic fix verified, NOT new independent wording certification',query190='fix/scope verified, NOT new independent wording certification; construction retained; full formal-work gate false',formal_training_ready=False,deployment=False,review_script_sha256=sha(Path(__file__)),files={f.name:sha(f) for f in O.iterdir() if f.is_file()}))
    print('independent_followup_review_complete summary_sha256='+sha(O/'summary.json'))

if __name__=='__main__':main()
