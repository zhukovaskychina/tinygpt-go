"""Build source-coherent elementary science candidates; never certify all facts."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ALIASES={'年级':'grade','任务':'task','题目':'question','选项':'options','答案':'answer',
         '解题思路':'solution','主题':'theme','类别':'category','知识点':'knowledge_point'}
THEMES={'生命科学':'生命科学','物质科学':'物质科学','地球与宇宙科学':'地球与宇宙科学',
        '地球与宇宙':'地球与宇宙科学','地球系统与宇宙科学':'地球与宇宙科学',
        '技术与工程':'技术与工程','技术科学':'技术与工程','技术工程与社会':'技术与工程'}
YES={'yes','true','正确','对','是'};NO={'no','false','错误','错','否'}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def compact(text):return re.sub(r'\s+',' ',str(text)).strip()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()


def canonical_text(text):
    text=compact(text).replace('％','%');out=[]
    for i,ch in enumerate(text):
        if ch.isspace():continue
        if unicodedata.category(ch).startswith('P'):
            numeric_separator=0<i<len(text)-1 and text[i-1].isdigit() and text[i+1].isdigit()
            if ch not in '-/%' and not numeric_separator:continue
        out.append(ch)
    return ''.join(out)


def document_key(question,options):
    return digest(canonical([canonical_text(question),sorted(canonical_text(x) for x in options)]))


def options_of(raw, task):
    if raw is None and task=='判断题':return ['Yes','No']
    if isinstance(raw,list):return [compact(x) for x in raw]
    text=compact(raw)
    try:
        values=json.loads(text)
        if isinstance(values,list):return [compact(x) for x in values]
    except (ValueError,TypeError):pass
    if not text.startswith('[') or not text.endswith(']'):raise ValueError('unparsed_options')
    values=[x.strip().strip('"\'') for x in text[1:-1].split(',')]
    if not 2<=len(values)<=6 or any(not x for x in values):raise ValueError('unparsed_options')
    return values


def conclusion_index(thought, options, judgment):
    claims=re.findall(r'(?:正确)?答案(?:应该是|应该为|应为|应选|是|为|选)\s*[：:]?\s*([^。；！?\n]+)',thought)
    if judgment:
        claims+=re.findall(r'(?:这个|这种)?(?:说法|判断)(?:是|为)(正确|错误)',thought[-100:])
    if not claims:return None
    indices=[claim_index(claim,options,judgment) for claim in claims]
    known={i for i in indices if i is not None}
    if len(known)>1:return -2
    if None in indices or not known:return None
    return next(iter(known))


def claim_index(claim,options,judgment):
    claim=claim.strip(' \t“”‘’\'"。；，,（）()')
    if judgment:
        token=re.match(r'(Yes|No|true|false|正确|错误|对|错|是|否)(?:[\s，,。；]|$)',claim,re.I)
        if token:return 0 if token[1].lower() in YES else 1
        return None
    letter=re.match(r'(?:选项\s*)?([A-F])(?:[。；，,\s）)]|$)',claim)
    if letter:return ord(letter[1])-ord('A')
    ordinal=re.match(r'第([一二三四五六])个(?:选项|答案)',claim)
    if ordinal:return '一二三四五六'.index(ordinal[1])
    matches=[]
    for i,option in enumerate(options):
        if claim==option or any(claim.startswith(option+c) for c in ('”','"','’',"'",'，',',','（','(')):
            matches.append(i)
    return matches[0] if len(matches)==1 else None


def admit(raw, source_id):
    r={key:raw.get(key,raw.get(alias)) for key,alias in ALIASES.items()}
    task=r['任务']
    if task not in ('选择题','判断题'):return None,'unknown_task'
    question=compact(r['题目'] or '')
    if re.search(r'(?:如|下|上|左|右)图|图中|图示|读图|看图|下表|表中',question):return None,'requires_missing_visual_context'
    grade_match=re.search(r'([1-6一二三四五六])(?:小学|年级)',str(r['年级']))
    if not grade_match:return None,'unknown_grade'
    g=grade_match[1];grade=int(g) if g.isdigit() else '一二三四五六'.index(g)+1
    theme=THEMES.get(compact(r['主题']))
    if theme is None:return None,'unknown_or_multisubject_theme'
    try:options=options_of(r['选项'],task)
    except ValueError:return None,'unparsed_options'
    judgment=task=='判断题'
    if judgment and [x.lower() for x in options] not in (['yes','no'],['true','false'],['是','否'],['正确','错误']):
        return None,'unknown_judgment_option_order'
    label=r['答案']
    if judgment and isinstance(label,(str,bool)):
        label_text=str(label).lower()
        if label_text in YES:label=0
        elif label_text in NO:label=1
    try:
        if isinstance(label,bool) or label is None:raise ValueError()
        index=int(label)
        if str(label).strip()!=str(index) or not 0<=index<len(options):raise ValueError()
    except (TypeError,ValueError):return None,'invalid_answer_index'
    thought=compact(r['解题思路'] or '')
    conclusion=conclusion_index(thought,options,judgment)
    if conclusion==-2:return None,'conflicting_explicit_conclusions'
    if conclusion is None:return None,'no_unique_explicit_conclusion'
    if conclusion!=index:return None,'label_explanation_conflict'
    if judgment:
        prompt=f'请判断下面的说法是否正确，只回答“正确”或“错误”：{question}'
        answer=('正确','错误')[index]+'。'
    else:
        listed=' '.join(f'{chr(65+i)}.{option}' for i,option in enumerate(options))
        prompt=f'{question} 选项：{listed} 请给出正确选项的字母及内容。'
        answer=chr(65+index)+'：'+options[index]+'。'
    if not question or len(prompt)+len(answer)+100>2048:return None,'empty_or_over_context'
    group=document_key(question,options)
    return {'id':'csq-'+str(source_id),'document_id':group,'capability':'knowledge','subject':'knowledge',
            'category':'csq_science','grade':grade,'science_subject':theme,'topic':compact(r['类别'] or ''),
            'question_type':task,'source_id':str(source_id),'source_question':question,'source_options':options,
            'gold_index':index,'gold_option_text':options[index],
            'source_thought_audit_only':thought,
            'quality_status':'source_index_and_explicit_conclusion_agree; scientific_correctness_not_fully_reviewed',
            'messages':[{'role':'user','content':prompt},{'role':'assistant','content':answer}]},None


def explanation_row(row):
    result=dict(row)
    result['id']=row['id']+'-explain'
    result['format']='explanation'
    prompt=row['messages'][0]['content']
    prompt=prompt.replace('请只回答正确选项的字母。','请给出正确选项并简要解释理由。').replace('只回答“正确”或“错误”','先回答“正确”或“错误”，再简要解释理由')
    result['messages']=[{'role':'user','content':prompt},
        {'role':'assistant','content':row['messages'][-1]['content']+row['source_thought_audit_only']}]
    return result


def build_course(source,out):
    source=Path(source);out=Path(out)
    if out.exists():raise FileExistsError(out)
    raw=json.loads(source.read_text(encoding='utf-8-sig'));accepted={};rejected=Counter();quarantine=[]
    for identifier,value in raw.items():
        if identifier=='11004':
            rejected['independent_semantic_review_failed']+=1
            quarantine.append({'source_id':identifier,'reason':'Confuses total fresh water share with usable fresh water; independent review USGS distribution evidence','raw':value})
            continue
        row,reason=admit(value,identifier)
        if reason:
            rejected[reason]+=1;quarantine.append({'source_id':identifier,'reason':reason,'raw':value});continue
        group=row['document_id']
        if group in accepted:
            previous=accepted[group]
            if canonical_text(previous['gold_option_text'])!=canonical_text(row['gold_option_text']):
                rejected['duplicate_question_conflicting_gold']+=1
                raise ValueError('source contains admitted duplicate question with conflicting gold; inspect before freezing')
            rejected['duplicate_question']+=1;continue
        split_key=int(group[:8],16)%10
        row['split']='opened-dev' if split_key==0 else ('opened-test' if split_key==1 else 'train')
        accepted[group]=row
    out.mkdir(parents=True)
    counts=Counter();tokens=Counter();coverage=defaultdict(Counter)
    handles={split:(out/f'{split}.jsonl').open('x',encoding='utf-8',newline='\n') for split in ('train','opened-dev','opened-test')}
    unreviewed=[]
    try:
        for group,row in sorted(accepted.items()):
            split=row['split']
            # Independent review found scientifically incorrect explanations
            # despite coherent final choices. Explanations stay audit-only.
            unreviewed.append(dict(explanation_row(row),quality_status='unreviewed_explanation_NOT_FOR_TRAINING'))
            for variant in (dict(row,format='direct'),):
                if sum(len(m['content'])+3 for m in variant['messages'])+100>2048:
                    rejected['explanation_context_limit']+=1;continue
                handles[split].write(canonical(variant)+'\n');counts[split]+=1
                tokens[split]+=sum(len(m['content']) for m in variant['messages'])
            coverage[split][f"grade{row['grade']}|{row['science_subject']}"]+=1
    finally:
        for handle in handles.values():handle.close()
    (out/'quarantine.jsonl').write_text(''.join(canonical(r)+'\n' for r in quarantine),encoding='utf-8',newline='\n')
    (out/'explanations.unreviewed.jsonl').write_text(''.join(canonical(r)+'\n' for r in unreviewed),encoding='utf-8',newline='\n')
    manifest={'schema':'knowledge-course-v4','source_path':str(source.resolve()),'source_sha256':sha(source),
              'source_rows':len(raw),'accepted_unique_questions':len(accepted),'split_rows':dict(counts),
              'content_tokens':dict(tokens),'grade_subject_coverage':{k:dict(v) for k,v in coverage.items()},
              'rejected':dict(rejected),'split_policy':'punctuation/whitespace-normalized question plus sorted normalized options; decimal/minus/fraction separators retained; no document crosses split',
              'answer_policy':'Index is zero-based; independently extracted explicit conclusions must agree. Never silently relabel. Only direct judgments or selected letter+option text are supervised; all source explanations are audit-only after actual scientific errors were found.',
              'exposure':'one instruction per admitted source question; no duplicated explanations for scale',
              'upstream_split_status':'README describes80/10/10 but pinned JSON/repository has no split field/files; original official test membership not recoverable. Our opened-dev/opened-test are hash-grouped, not claimed pristine blind tests; source review has opened examples.',
              'readiness':{'training_ready':False,'deployment':False,'limits':['Science only, not a complete primary-school knowledge course.',
                    'Source coherence is not full scientific semantic validation; source assertions/conditional wording need review.',
                    'Missing-visual, ambiguous and conflicting items quarantined; no model training or evaluation performed.']},
              'builder_sha256':sha(__file__)}
    manifest['files']={p.name:{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(out.iterdir())}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path('data/course-expansion-sources-v1/csq/CSQ_V1.5.json'))
    parser.add_argument('--out',type=Path,default=Path('data/knowledge-course-v4'))
    args=parser.parse_args();print(json.dumps(build_course(args.source,args.out),ensure_ascii=False,indent=2))
