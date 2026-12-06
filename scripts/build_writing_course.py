#!/usr/bin/env python3
"""Freeze a reviewed writing candidate and keep unreviewed student work apart.

No model execution, synthetic student identities, prompt-conflict deduplication,
or automatic semantic grading. Original full works, review notes and edits are
retained. BNU use is limited to teaching/research with source acknowledgement.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import zlib

GENRES = ('记叙', '写人', '写景', '状物', '想象', '应用文')
GRADE_LENGTH_BANDS = {1:(100,180),2:(130,230),3:(180,300),4:(220,380),5:(280,480),6:(300,600)}
BNU_URL = 'https://aic-fe.bnu.edu.cn/cgzs/kfsj/xxszskszw/index.html'
ATTRIBUTION = '本数据集来源于北京师范大学未来教育高精尖中心何克抗教授主持的“基础教育跨越式发展创新试验研究”项目，特致感谢！'
ROOT = Path(__file__).resolve().parents[1]
PERSONA_PATH = ROOT/'data/persona/rabbit.json'


def sha(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def load_rows(path):
    return [json.loads(x) for x in Path(path).read_text(encoding='utf8').splitlines() if x.strip()]


def clean_content(text):
    """Only whitespace and unambiguous count metadata are removable.

    Fullwidth digits are matched without normalizing the actual essay. A bare
    count must follow sentence-ending punctuation; body numbers are preserved.
    Every removed substring is recorded. No guessed typo correction occurs.
    """
    text = text.strip()
    edits = []
    patterns = (r'\s*[（(]?(?:总\s*)?字数\s*[：:]?\s*[0-9０-９]{1,5}\s*(?:个?字)?\s*[）)]?\s*$',
                r'\s*[（(](?:共|总计)?\s*[0-9０-９]{1,5}\s*个?字\s*[）)]\s*$',
                r'(?<=[。！？!?])\s*[0-9０-９]{2,4}\s*(?:个?字)?\s*$')
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            edits.append({'kind':'count_footer', 'removed':match.group()})
            text=text[:match.start()].rstrip()
            break
    if re.search(r'\s', text):
        edits.append({'kind':'whitespace', 'before_sha256':sha(text)})
        text=re.sub(r'\s+', '', text)
    return text, edits


def quality_flags(body, grade):
    flags=[]
    if grade not in range(1,7): flags.append('unknown_grade')
    if not 100<=len(body)<=1200: flags.append('length_outside_candidate_range')
    if not body or body[-1] not in '。！？!?”': flags.append('incomplete_ending')
    if re.search(r'字数[：:]|[0-9０-９]{2,5}$', body): flags.append('ambiguous_count_metadata')
    sentences=[s for s in re.split('[。！？!?]', body) if len(s)>=4]
    if any(n>=3 for n in Counter(sentences).values()): flags.append('repeated_sentence')
    if re.search(r'(.{12,60})\1\1',body): flags.append('repeated_span')
    if body.count('“')!=body.count('”') or body.count('（')!=body.count('）'): flags.append('unbalanced_punctuation')
    if re.search(r'的的|地地|得得|[，、]{2}',body): flags.append('visible_typo_or_punctuation')
    if '\r' in body or '\n' in body: flags.append('multiline')
    return flags


def normalized(body):
    return ''.join(c for c in unicodedata.normalize('NFKC',body) if c.isalnum())


def assign_groups(docs):
    """Content groups, never title groups; connected similar works stay together.

    Candidate retrieval uses rare 12-character windows; final threshold is
    SequenceMatcher >=.85, or >=.90 containment of the shorter work. This is
    a conservative textual leakage check, not a plagiarism/semantic oracle.
    """
    parent=list(range(len(docs)))
    def find(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    texts=[normalized(d['body']) for d in docs]
    exact={}
    inverted=defaultdict(list)
    signatures=[]
    for i,text in enumerate(texts):
        key=sha(text)
        if key in exact:union(i,exact[key])
        else:exact[key]=i
        # Content-selected windows survive a one-character insertion at the
        # beginning; position-strided windows would miss all their alignments.
        all_windows={text[j:j+12] for j in range(max(0,len(text)-11))}
        windows={w for w in all_windows if zlib.crc32(w.encode('utf8'))%6==0}
        signatures.append(windows)
        for w in windows:inverted[w].append(i)
    checked=0
    for i,windows in enumerate(signatures):
        hits=Counter(j for w in windows for j in inverted[w] if j<i and len(inverted[w])<=40)
        for j,n in hits.items():
            if n<2 or find(i)==find(j):continue
            a,b=texts[i],texts[j]
            if min(len(a),len(b))<.65*max(len(a),len(b)):continue
            checked+=1
            matcher=SequenceMatcher(None,a,b,autojunk=False)
            if matcher.ratio()>=.85 or sum(m.size for m in matcher.get_matching_blocks())>=.90*min(len(a),len(b)):
                union(i,j)
    members=defaultdict(list)
    for i,d in enumerate(docs):members[find(i)].append(d['document_id'])
    for i,d in enumerate(docs):
        group='writing-'+sha('|'.join(sorted(members[find(i)])))[:20]
        bucket=int(sha(group)[:8],16)%100
        d['similarity_group']=group
        d['split']='train' if bucket<80 else ('opened-dev' if bucket<90 else 'sealed')
    return {'comparison_count':checked,'groups':len(members),'multi_document_groups':sum(len(x)>1 for x in members.values()),
            'method':'shift-invariant CRC-selected rare 12-char windows then >=.85 sequence similarity or >=.90 shorter containment; exact normalized text union; connected components',
            'limitation':'semantic paraphrase and undetected plagiarism remain possible; source BNU is already public/opened, sealed is a construction-only split, not a historically blind benchmark'}


def coverage(docs):
    counts=Counter((d['grade'],d['genre']) for d in docs)
    cells=[{'grade':g,'genre':genre,'unique_works':counts[g,genre]} for g in range(1,7) for genre in GENRES]
    return {'cells':cells,'missing_cells':[c for c in cells if c['unique_works']<2], 'target_min_unique_works_per_cell':2}


def make_rows(doc):
    common={k:doc[k] for k in ('document_id','grade','genre','split','similarity_group','source','source_kind','quality_status','body_sha256')}
    common.update(capability='essay',subject='writing')
    grade='一二三四五六'[doc['grade']-1]
    prompt=doc.get('prompt') or f'请写一篇适合小学{grade}年级的{doc["genre"]}作文，题目是《{doc["title"]}》。内容完整，写成一段。'
    rows=[dict(common,id=doc['document_id']+'-full',category='writing_full_'+doc['genre'],
               messages=[{'role':'user','content':prompt},{'role':'assistant','content':doc['body']}])]
    if doc.get('outline'):
        rows.append(dict(common,id=doc['document_id']+'-outline',category='writing_outline',
                    messages=[{'role':'user','content':f'我准备写《{doc["title"]}》，内容是：{doc["outline_brief"]}请给我一个简短提纲。'},
                              {'role':'assistant','content':doc['outline']}]))
    if doc.get('revision_draft'):
        rows.append(dict(common,id=doc['document_id']+'-revision',category='writing_revision',
                    messages=[{'role':'user','content':f'请修改下面这段《{doc["title"]}》的草稿，{doc["revision_goal"]}草稿：{doc["revision_draft"]}'},
                              {'role':'assistant','content':doc['body']}]))
    if doc.get('expansion_draft'):
        rows.append(dict(common,id=doc['document_id']+'-expand',category='writing_expansion',
                    messages=[{'role':'user','content':f'请把这段《{doc["title"]}》扩写成适合小学{grade}年级的完整短文，保持原来的事件顺序：{doc["expansion_draft"]}'},
                              {'role':'assistant','content':doc['body']}]))
    return rows


def build_course(bnu_path,authored_path,out,review_path=None,persona_path=PERSONA_PATH):
    out=Path(out)
    if out.exists():raise FileExistsError(f'refusing frozen output overwrite: {out}')
    reviews={r['source_index']:r for r in load_rows(review_path)} if review_path else {}
    docs=[]
    for index,source in enumerate(load_rows(bnu_path)):
        original=source['content']; body,edits=clean_content(original)
        match=re.fullmatch(r'G0?([1-6])',source.get('grade',''))
        grade=int(match[1]) if match else 0
        review=reviews.get(index)
        if review and review.get('source_body_sha256')!=sha(original):raise ValueError(f'BNU review source changed at {index}')
        if review and review.get('corrected_body'):
            body=review['corrected_body']
            edits.append({'kind':'reviewed_editorial_correction','note':review['note'],'before_sha256':sha(clean_content(original)[0])})
        flags=quality_flags(body,grade)
        accepted=bool(review and review['status']=='student_edited_reviewed' and not flags)
        docs.append({'document_id':f'bnu-{index:05d}-{sha(original)[:12]}','title':source['title'], 'body':body,
                     'original_body':original,'original_body_sha256':sha(original),'body_sha256':sha(body),
                     'source_row':index,'source':BNU_URL,'source_kind':'real_student_exam_edited' if accepted else 'real_student_exam',
                     'license':'teaching_research_only_with_attribution', 'grade':grade,'genre':review.get('genre','未审核') if review else '未审核',
                     'quality_status':'student_edited_reviewed' if accepted else ('rejected_review' if review else 'pending_semantic_review'),
                     'quality_flags':flags,'edits':edits,'review':review or {'status':'not_reviewed','note':'机械规则不能证明题文、错别字、事实与完整性；不进入候选训练'},
                     'candidate_eligible':accepted})
    for row in load_rows(authored_path):
        body,edits=clean_content(row['body'])
        if body!=row['body']:raise ValueError(f'authored source requires pre-cleaned complete text: {row["document_id"]}')
        if row['genre'] not in GENRES:raise ValueError('unknown genre')
        flags=quality_flags(body,row['grade'])
        if flags:raise ValueError(f'authored quality flags {row["document_id"]}: {flags}')
        low,high=GRADE_LENGTH_BANDS[row['grade']]
        if not low<=len(body)<=high:raise ValueError(f'authored grade {row["grade"]} length must be {low}..{high} Unicode codepoints')
        if row['review']['status']!='authored_rubric_checked':raise ValueError('missing authored review')
        docs.append(dict(row,body_sha256=sha(body),source='local_ai_original_2026-12-03',source_kind='AI_original_not_student',
                         license='AI_generated_local_candidate',quality_status='authored_rubric_checked',quality_flags=[],edits=[],candidate_eligible=True))
    if len({d['document_id'] for d in docs})!=len(docs):raise ValueError('duplicate document id')
    grouping=assign_groups(docs)
    candidates=[d for d in docs if d['candidate_eligible']]
    # Keep at least one train work in each represented grade/genre. Whole text
    # components move together; no derivative or similar article crosses split.
    adjusted=[]
    for grade in range(1,7):
        for genre in GENRES:
            cell=[d for d in candidates if d['grade']==grade and d['genre']==genre]
            if cell and not any(d['split']=='train' for d in cell):
                group=min(cell,key=lambda d:d['document_id'])['similarity_group']
                for d in docs:
                    if d['similarity_group']==group:d['split']='train'
                adjusted.append({'grade':grade,'genre':genre,'group':group})
    grouping['train_coverage_adjustments']=adjusted
    rows=[r for d in candidates for r in make_rows(d)]
    persona=json.loads(Path(persona_path).read_text(encoding='utf8'))
    prefix='角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n'.format(**persona)
    for row in rows:
        # Exactly the project's character-tokenizer envelope after append-vocab.
        row['content_character_tokens']=sum(len(m['content']) for m in row['messages'])
        row['encoded_character_tokens']=2+len(prefix)+sum(3+len(m['content']) for m in row['messages'])
        if row['encoded_character_tokens']>2048:raise ValueError(f'context overflow: {row["id"]}')
        if any('\n' in m['content'] or '\r' in m['content'] for m in row['messages']):raise ValueError('multiline message')
    out.mkdir(parents=True)
    outputs={}
    def write(name,values):
        path=out/name
        with path.open('x',encoding='utf8',newline='\n') as f:
            for value in values:f.write(dumps(value)+'\n')
        outputs[name]={'sha256':file_sha(path),'rows':len(values)}
    write('documents.jsonl',docs)
    write('quarantine.jsonl',[d for d in docs if not d['candidate_eligible']])
    for split in ('train','opened-dev','sealed'):write(split+'.jsonl',[r for r in rows if r['split']==split])
    write('candidate-all.jsonl',rows)
    counts=Counter(d['quality_status'] for d in docs)
    by_split={s:{'rows':sum(r['split']==s for r in rows),'unique_works':sum(d['split']==s for d in candidates),
                 'content_character_tokens':sum(r['content_character_tokens'] for r in rows if r['split']==s),
                 'encoded_character_tokens':sum(r['encoded_character_tokens'] for r in rows if r['split']==s)} for s in ('train','opened-dev','sealed')}
    manifest={'version':'writing-course-v1','created_at':'2026-12-03','deployment':False,'training_ready':False,
              'source_inputs':{'bnu':{'path':str(bnu_path),'sha256':file_sha(bnu_path),'rows':sum(d['source'].startswith('https:') for d in docs)},
                               'authored':{'path':str(authored_path),'sha256':file_sha(authored_path)},
                               'reviews':{'path':str(review_path),'sha256':file_sha(review_path)} if review_path else None,
                               'persona':{'path':str(persona_path),'sha256':file_sha(persona_path)},'builder_sha256':file_sha(__file__)},
              'upstream':{'url':BNU_URL,'download_url':'https://aic-fe.bnu.edu.cn/fj/xiaoxuesheng/student.xlsx',
                          'license':'teaching/research only; not an unrestricted commercial license','required_attribution':ATTRIBUTION,
                          'official_grades':[1,2,3,4,5],'upstream_commit':None,'upstream_commit_note':'official HTTP dataset, not a Git source; local input file SHA is frozen'},
              'quality_counts':dict(counts),'source_grade_counts':dict(Counter(str(d['grade']) for d in docs if d['source']==BNU_URL)),
              'candidate_unique_works':len(candidates),'candidate_rows':len(rows),'splits':by_split,
              'authored_coverage':coverage([d for d in candidates if d['source_kind']=='AI_original_not_student']),
              'candidate_coverage':coverage(candidates),'train_coverage':coverage([d for d in candidates if d['split']=='train']),
              'authored_grade_length_bands':GRADE_LENGTH_BANDS,'category_counts':dict(Counter(r['category'] for r in rows)),
              'grouping':grouping,'same_title_distinct_works':'permitted; multi-reference outputs are not same-prompt label conflicts',
              'token_accounting':{'definition':'Unicode codepoint tokens for character tokenizer after append-vocabulary; encoded adds exact persona/BOS/EOS and 问：/答：+newline',
                                  'max_encoded_character_tokens':max([r['encoded_character_tokens'] for r in rows],default=0),'required_context':2048,
                                  'total_unique_body_character_tokens':sum(len(d['body']) for d in candidates),
                                  'current_checkpoint_tokenizer_oov':'not evaluated here; coordinator must freeze append-vocabulary and validate actual encoder'},
              'evaluation_policy':'rubric content/topic/structure/ending/stop; multi-reference writing cannot use exact match as quality metric; sealed construction split has not run model outputs but authored by this agent and public source is not historically blind',
              'limitations':['AI rubric review is not an independent teacher review','BNU unreviewed/rejected works are isolated and not trainable candidates','G06 real-student source absent','no broad6000 ingestion','No model training or inference; candidate coverage is not model competence','training mixture/exposure and current-vocabulary migration remain coordinator work'],
              'outputs':outputs}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return manifest


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--bnu',type=Path,default=ROOT/'data/writing-course-v1-sources/bnu.raw.jsonl')
    ap.add_argument('--authored',type=Path,default=ROOT/'data/writing-course-v1-sources/authored.jsonl')
    ap.add_argument('--reviews',type=Path,default=ROOT/'data/writing-course-v1-sources/bnu-reviews.jsonl')
    ap.add_argument('--out',type=Path,default=ROOT/'data/writing-course-v1')
    args=ap.parse_args()
    result=build_course(args.bnu,args.authored,args.out,args.reviews)
    print(json.dumps({k:result[k] for k in ('candidate_unique_works','candidate_rows','quality_counts','splits','authored_coverage')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
