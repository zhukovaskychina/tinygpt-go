"""Local-only provenance/pattern inventory and bounded30 reading selection.

Not a corpus quality pass, privacy certification, upload file, or GPU job plan.
Primary BNU, old1939 and every existing frozen source remain read-only.
"""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re

from build_elementary_comprehensive import clean_essay_footer
from prepare_balanced_writing import legacy_title_is_meaningful

ROOT=Path(__file__).resolve().parents[1]
PRIMARY=Path('D:/workspaces/GolandProjects/tinygpt-go/data/essays/bnu.jsonl')
PRIMARY_SHA='23acf3d8edece4cc8016e47228e72d3fa3fedc52f5359d8526985a4f004fa51c'
OLD=ROOT/'data/balanced-writing-v1/plan/legacy.sources.jsonl'
OLD_SHA='1e89ef8be0d310ba7f8204b1b9453915f1282645c82147dab95470595d3538a4'
MAP=ROOT/'data/balanced-writing-v1/legacy-body-pilot-v1/frozen/legacy1939-grade-map.local-only.jsonl'
MAP_SHA='6dde8b169458dd241711c7fe12ba07405229ccec0115cf28023ff1632bcc5e40'
FORBIDDEN=ROOT/'data/balanced-writing-v1/plan/forbidden_entities.json'
FORBIDDEN_SHA='f48dd4110221b2c1ee6b0245fa24d7b804a4460985692c705b335ea9518c7909'
PREPARED=[ROOT/('data/balanced-writing-v1/'+x+'/frozen/sources.local-only.jsonl') for x in
          ('legacy-body-pilot-v1','legacy-plain200-v3','legacy-plain200-v4')]
OPENED20=ROOT/'data/balanced-writing-v1/legacy-body-pilot-v1/independent-source-review-v1/reviews.local-only.jsonl'
OPENED10=ROOT/'out/balanced-course-training-20261203/legacy-plain200-v4-first10-independent-v1/reviews.actual10.local-only.jsonl'
OUT=ROOT/'data/balanced-writing-v1/bnu8119-inventory-v3'
PRIOR_SAMPLE=ROOT/'data/balanced-writing-v1/bnu8119-inventory-v2/sample30.full.local-only.jsonl'
LABELS=tuple('【'+x+'】' for x in ('对话','作文','解题','推理','工具','推导'))

SURNAME='赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛范彭鲁韦马苗方任袁柳鲍史唐费薛雷贺倪汤滕殷罗毕郝邬安常乐于傅皮卞齐康伍余元顾孟平黄和穆萧尹姚邵汪祁毛狄米贝明臧计伏成戴宋茅庞熊纪舒屈项祝董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞万支柯管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉龚程邢裴陆荣翁荀羊惠甄曲封芮储靳段富焦侯全秋仲伊宫宁仇栾甘武符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴胥能苍双闻莘党翟谭贡劳姬申扶堵冉宰郦雍郤璩桑桂濮牛寿通边扈燕冀浦尚农温庄晏柴瞿阎连茹习艾鱼容向古易慎戈廖庾终居衡步都耿满弘国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公'
PATTERNS={
 'phone_candidate':r'(?<!\d)1[3-9]\d{9}(?!\d)',
 'email_candidate':r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',
 'long_numeric_identifier_candidate':r'(?<!\d)\d{15,18}[0-9Xx]?(?!\d)',
 'explicit_identifier_field':r'(?:电话|手机号|学号|身份证号|邮编)\s*[:：]\s*[0-9Xx@.+ -]{3,36}|住址\s*[:：]\s*[^，。！？；\n]{1,36}',
 'explicit_byline_or_school_field':r'(?:作者|姓名|学校|班级|指导老师|辅导老师)\s*[:：]\s*[^，。！？；\n]{1,36}',
 'street_number_candidate':r'[\u4e00-\u9fff]{2,16}(?:街|路|巷)\s*\d+(?:号|弄)|\d+号楼\d*单元',
 'class_identifier_candidate':r'[一二三四五六1-6]年(?:级)?[一二三四五六七八九十\d]{1,3}班',
 'self_named_person_candidate':r'(?:我叫|我名叫|我的名字是|我的名字叫)(?P<name>['+SURNAME+r'][\u4e00-\u9fff]{1,3})(?=[，。！？；、\s]|$)',
 'terminal_byline_candidate':r'(?:^|[\n\r]|[。！？])(?P<name>['+SURNAME+r'][\u4e00-\u9fff]{1,3})\s*$',
}
GENERIC_NAMES={'爸爸','妈妈','爷爷','奶奶','哥哥','姐姐','弟弟','妹妹','外公','外婆','老师','小朋友','同学','小白兔','小猫','小狗','大家','朋友','孩子','什么','谢谢','高兴','再见','明白','开心','快乐','美丽','于是我','后来我','当时我','但是我','最后我','谢谢你'}
KNOWN_NAME_SHAPED_SCHOOLS=('希望小学','阳光小学','蓝天小学','光明小学','育才小学','森林小学')
MANUAL_SOURCE_RISKS={
 6680:[('郑宇阳','peer_name_in_student_school_narrative','全文已读，姓名出现在体育课同学叙事，regex未捕获；是否真实身份尚未确认，匿名化仅待审不执行。')],
 2349:[('刘思卓','narrator_name_in_school_dialogue','全文已读，姓名指向第一人称回忆中的学生，regex未捕获；是否真实身份尚未确认。')],
 7142:[('拉哈山','geographic_linkage_review','县名写某地但多个具体地标可能共同定位；公共景点不等于已发现学生地址。'),
       ('东林寺','geographic_linkage_review','同一县域叙事中的地标组合，待语义隐私/事实复核。'),
       ('哈北新城','geographic_linkage_review','同一县域叙事中的地标组合，待语义隐私/事实复核。'),
       ('五方天雅','geographic_linkage_review','同一县域叙事中的地标组合，待语义隐私/事实复核。')],
}


def dumps(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(x):return hashlib.sha256(x.encode('utf8')).hexdigest()
def file_sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def rows(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
def normalize(body):return clean_essay_footer(re.sub(r'\s+','',body))


def privacy_candidates(text,index=None):
    """Record exact potential identifiers; do not certify identity or anonymize."""
    hits=[]
    for kind,pattern in PATTERNS.items():
        for m in re.finditer(pattern,text):
            if 'name' in m.groupdict() and m['name'] in GENERIC_NAMES:continue
            if kind=='explicit_byline_or_school_field' and ('某某' in m.group() or re.search(r'姓名[:：]\s*小熊、青蛙、甲虫',m.group())):continue
            hits.append(dict(kind=kind,quote=m.group(),start=m.start(),end=m.end(),
                 certainty='pattern_candidate_not_verified_personal_identity_or_address'))
    # Precision correction from actual hit review: 后面/故事当中学, 留恋小学,
    # 考进重点中学 etc are not school names. Match known name-shaped mentions
    # and explicit naming constructions, rather than a greedy Chinese suffix.
    # This conservative list can miss other actual names; every row stays
    # privacy_semantic_review_required and no text is declared deidentified.
    school_pattern='|'.join(map(re.escape,KNOWN_NAME_SHAPED_SCHOOLS))+r'|(?:就读于|学校名为|学校名称为|学校叫)([\u4e00-\u9fff]{2,16}(?:学校|小学|中学))'
    for m in re.finditer(school_pattern,text):
        name=m.group()
        generic_prefix=r'^(?:我爱|我喜欢|我在|我们在|我来到|来到|走进|这是|那是|这就是|就读于|学校名为|学校叫|以前|现在|原来|记得|还有|的|我们|我的|我们班的|我们的|你们的|他们的|他们|你们|一个|一所|这个|那个|这所|那所|某个|某所|某|这里的|那里的|美丽的|普通的|农村的|家乡的|上|读)'
        trimmed=name
        while True:
            stripped=re.sub(generic_prefix,'',trimmed,count=1)
            if stripped==trimmed:break
            trimmed=stripped
        if trimmed in {'小学','中学','学校'}:continue
        if '某' in trimmed:continue
        if name.endswith('小学') and re.search(r'(?:上|读)(?:了|完|过)?小学$',name):continue
        # Source character strings can describe a fictional school too. This
        # is review evidence, never a claim that a real student's address was found.
        hits.append(dict(kind='named_institution_candidate',quote=m.group(),start=m.start(),end=m.end(),
             certainty='name_shaped_mention_not_verified_student_affiliation_or_address'))
    for quote,kind,reason in MANUAL_SOURCE_RISKS.get(index,[]):
        assert quote in text
        for m in re.finditer(re.escape(quote),text):
            hits.append(dict(kind=kind,quote=quote,start=m.start(),end=m.end(),reason=reason,
                certainty='manual_contextual_risk_not_verified_actual_identity_or_home_address'))
    return hits


def build(out=OUT):
    if out.exists():raise FileExistsError('refuse overwrite '+str(out))
    expected={PRIMARY:PRIMARY_SHA,OLD:OLD_SHA,MAP:MAP_SHA,FORBIDDEN:FORBIDDEN_SHA}
    for path,value in expected.items():assert file_sha(path)==value,path
    bnu=rows(PRIMARY);old=rows(OLD);mapping=rows(MAP);forbidden=json.loads(FORBIDDEN.read_text(encoding='utf8'))
    assert len(bnu)==8119 and len(old)==len(mapping)==1939 and len(set(forbidden))==640
    old_by_id={x['document_id']:x for x in old};legacy_by_index=defaultdict(list)
    for m in mapping:
        for i in m['bnu_raw_indices']:
            body,_,_=normalize(bnu[i]['content'])
            assert body==old_by_id[m['legacy_id']]['original_body']
            assert sha(body)==m['legacy_body_sha256']
            legacy_by_index[i].append(m['legacy_id'])
    prepared=defaultdict(list);extra_hashes={}
    for p in PREPARED:
        extra_hashes[str(p.relative_to(ROOT))]=file_sha(p)
        for x in rows(p):
            assert sha(dumps(bnu[x['bnu_raw_index']]))==x['bnu_raw_row_sha256']
            prepared[x['bnu_raw_index']].append(str(p.relative_to(ROOT)))
    old20={x['original_work_id'] for x in rows(OPENED20)}
    old10={x['legacy_id'] for x in rows(OPENED10)}
    for p in (OPENED20,OPENED10):extra_hashes[str(p.relative_to(ROOT))]=file_sha(p)
    forbidden_re=re.compile('|'.join(map(re.escape,sorted(forbidden,key=lambda x:(-len(x),x)))))
    inventory=[]
    for i,row in enumerate(bnu):
        raw=row['content'];body,removed,ambiguous=normalize(raw);text=row['title']+'\n'+raw
        privacy=privacy_candidates(text,i)
        held=[dict(quote=m.group(),start=m.start(),end=m.end()) for m in forbidden_re.finditer(text)]
        labels=[dict(label=x,count=text.count(x)) for x in LABELS if x in text]
        legacy_ids=legacy_by_index.get(i,[])
        opened=[]
        if any(x in old20 for x in legacy_ids):opened.append('independent_full_source_review_original20')
        if any(x in old10 for x in legacy_ids):opened.append('current_actual_full_source_review_legacy200_first10')
        if i==0:opened.append('current_inventory_initial_full_row_preview')
        partial=i<12
        grade_ok=row['grade'] in ('G01','G02','G03','G04','G05')
        risk_flags=sorted({x['kind'] for x in privacy})
        # Conservative dispatch-screen candidates only, with an honest list
        # of potential identifiers. The script neither sends nor fixes text.
        screen=grade_ok and not held and not labels and not privacy
        inventory.append(dict(source_document_id=f'bnu-primary-row-{i:05}',raw_index_zero_based=i,
            source_line_one_based=i+1,source_primary_sha256=PRIMARY_SHA,raw_row_sha256=sha(dumps(row)),
            raw_body_sha256=sha(raw),legacy_normalized_body_sha256=sha(body),source_title=row['title'],
            original_title_unknown=not legacy_title_is_meaningful(row['title']),source_grade=row['grade'],
            verified_grade_from_primary=grade_ok,raw_body_characters=len(raw),normalized_body_characters=len(body),
            legacy_footer_removed_for_match_only=removed,ambiguous_footer_flag=ambiguous,
            source_legacy1939_parents=legacy_ids,in_legacy1939=bool(legacy_ids),unused_by_legacy1939=not legacy_ids,
            previous_prepared_source_files=prepared[i],previously_prepared=bool(prepared[i]),
            opened_full_source_evidence=opened,opened_full_source_evidence_found=bool(opened),
            current_initial_partial_preview=partial,
            privacy_pattern_candidates=privacy,privacy_pattern_kinds=risk_flags,
            privacy_identity_confirmed=False,privacy_semantic_review_required=True,
            six_task_label_hits=labels,heldout640_name_hits=held,
            program_screen_candidate_only=screen,
            source_raw_row=row,source_url_local_only=row.get('source'),
            raw_name_replacement_performed=False,proposed_anonymization_performed=False,
            semantic_review_status='UNREVIEWED',semantic_or_plot_independence_not_proven=True,
            local_only_do_not_upload=True,training_ready=False,deployment=False))
    assert sum(x['in_legacy1939'] for x in inventory)==len(legacy_by_index)==1939
    assert sum(x['unused_by_legacy1939'] for x in inventory)==6180
    eligible=[x for x in inventory if x['unused_by_legacy1939'] and x['program_screen_candidate_only']
              and not x['opened_full_source_evidence_found'] and not x['current_initial_partial_preview']]
    selected=[]
    if PRIOR_SAMPLE.exists():
        extra_hashes[str(PRIOR_SAMPLE.relative_to(ROOT))]=file_sha(PRIOR_SAMPLE)
        for previous in rows(PRIOR_SAMPLE):
            x=dict(inventory[previous['raw_index_zero_based']])
            assert x['raw_body_sha256']==previous['raw_body_sha256'] and x['unused_by_legacy1939']
            x.update(reading_sample_band=previous['reading_sample_band'],
                selection='unchanged v2 length-tercile sample; keep newly found name/linkage risks visible, never resample them away',
                full_content_initial_review_pending=True)
            selected.append(x)
    else:
        for grade in ('G01','G02','G03','G04','G05'):
            group=sorted([x for x in eligible if x['source_grade']==grade],key=lambda x:(x['normalized_body_characters'],x['raw_body_sha256']))
            assert len(group)>=6
            for band in range(3):
                segment=group[len(group)*band//3:len(group)*(band+1)//3]
                for rank in (len(segment)//3,2*len(segment)//3):
                    x=dict(segment[rank]);x.update(reading_sample_band=('short','middle','long')[band],
                        selection='two interior deterministic length-tercile ranks per true G01–G05; program screen only',
                        full_content_initial_review_pending=True)
                    selected.append(x)
    assert len(selected)==len({x['raw_index_zero_based'] for x in selected})==30
    out.mkdir(parents=True)
    outputs={'inventory.local-only.jsonl':inventory,'unused6180.local-only.jsonl':[x for x in inventory if x['unused_by_legacy1939']],
        'privacy-pattern-review.local-only.jsonl':[x for x in inventory if x['privacy_pattern_candidates']],
        'anonymization-pending-not-applied.local-only.jsonl':[
            dict(source_document_id=x['source_document_id'],raw_index_zero_based=x['raw_index_zero_based'],
                 raw_body_sha256=x['raw_body_sha256'],source_title=x['source_title'],source_grade=x['source_grade'],
                 pattern_candidates=x['privacy_pattern_candidates'],
                 proposed_operation='none; inspect identifier role first; do not silently replace story character names',
                 final_query_and_semantics_review_required=True,local_only_do_not_upload=True,training_ready=False)
            for x in inventory if x['privacy_pattern_candidates']],
        'sample30.full.local-only.jsonl':selected}
    for name,rs in outputs.items():
        (out/name).write_text(''.join(dumps(x)+'\n' for x in rs),encoding='utf8',newline='\n')
    unused=[x for x in inventory if x['unused_by_legacy1939']]
    title_counts=Counter(x['source_title'] for x in inventory)
    m=dict(primary=str(PRIMARY),primary_sha256=PRIMARY_SHA,rows=len(inventory),raw_body_characters=sum(x['raw_body_characters'] for x in inventory),
        source_grades=dict(Counter(x['source_grade'] for x in inventory)),
        unique_raw_bodies=len({x['raw_body_sha256'] for x in inventory}),unique_legacy_normalized_bodies=len({x['legacy_normalized_body_sha256'] for x in inventory}),
        unique_raw_titles=len(title_counts),most_repeated_titles=title_counts.most_common(30),
        legacy1939_parents=len(mapping),raw_indices_matching_legacy1939=len(legacy_by_index),unused_by_legacy1939=len(unused),
        unused_source_grades=dict(Counter(x['source_grade'] for x in unused)),
        unused_program_screen_candidates=len([x for x in unused if x['program_screen_candidate_only']]),
        unused_program_screen_by_grade=dict(Counter(x['source_grade'] for x in unused if x['program_screen_candidate_only'])),
        unknown_grade_preserved=sum(not x['verified_grade_from_primary'] for x in inventory),no_G06_source_rows=True,
        previously_prepared_source_rows=sum(x['previously_prepared'] for x in inventory),
        prior_full_opened_evidence_rows=sum(bool(x['opened_full_source_evidence']) for x in inventory),
        prior_opened_by_legacy1939=dict(Counter('inside1939' if x['in_legacy1939'] else 'outside1939' for x in inventory if x['opened_full_source_evidence'])),
        current_partial_preview_rows=12,privacy_pattern_rows=sum(bool(x['privacy_pattern_candidates']) for x in inventory),
        privacy_pattern_row_counts={k:sum(k in x['privacy_pattern_kinds'] for x in inventory) for k in sorted({k for x in inventory for k in x['privacy_pattern_kinds']})},
        precision_corrections=['phone dialogue after 电话： is not a contact field','于是我 is not a terminal author name',
            '某某实验学校 is a placeholder, not identified real school','姓名：小熊、青蛙、甲虫 in fictional ransom note is not student byline',
            'generic 小学/中学 and 中学 as verb phrase are not school names'],
        manual_pattern_misses_found_in_same_sample=[6680,2349,7142],
        six_label_source_rows=sum(bool(x['six_task_label_hits']) for x in inventory),
        heldout640_name_source_rows=sum(bool(x['heldout640_name_hits']) for x in inventory),
        source_names_or_stories_modified=0,teacher_jobs_created=0,gpu_calls=0,formal_training_ready_rows=0,
        sample30=dict(rows=30,source_grades=dict(Counter(x['source_grade'] for x in selected)),
            grade_band_counts=dict(Counter(x['source_grade']+'-'+x['reading_sample_band'] for x in selected)),
            stratified_program_screen_sample_not_population_quality_estimator=True),
        source_and_prior_evidence_hashes={**{str(k):v for k,v in expected.items()},**extra_hashes},
        semantic_quality_of_full8119_not_reviewed=True,body_hash_uniqueness_is_not_plot_or_scenario_independence=True,
        privacy_patterns_are_not_real_identity_confirmation=True,privacy_experts_not_involved=True,
        licence='BNU teaching/research only; retain source attribution; upstream legal scope not independently reverified',
        attribution='北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目',
        local_only_do_not_upload=True,training_ready=False,deployment=False,
        files={name:file_sha(out/name) for name in outputs},script_sha256=file_sha(Path(__file__)))
    (out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    return m


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
