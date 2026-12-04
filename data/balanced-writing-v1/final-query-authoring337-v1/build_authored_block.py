import argparse,collections,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
INPUT=ROOT/'data/balanced-writing-v1/final-query-pending337-plan-v1/inputs.actual337.local-only.jsonl'
SHA='cfe3c606317a99c04f0b0a8befdd0e2c6b6d00e3b5d95dcc8617ba500a17af56'
def can(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(x):return hashlib.sha256(x.encode('utf-8') if isinstance(x,str) else x).hexdigest()
def rows(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def generic(d,a):
    if a.get('generic_query'):return a['generic_query']
    title=d['title'];scope=d['artifact_scope'];genre=d['genre']
    if scope.startswith('低年级'):return f'请以《{title}》为题写几句话。'
    if scope=='独立描写片段/扩写素材':return f'请围绕《{title}》写一个片段。'
    if scope=='完整实用文书':raise ValueError('Practical writing requires individually authored generic query: '+str(d['sequence']))
    name={'写人':'写人作文','写景':'写景作文','状物':'状物作文','想象':'想象故事','记叙':'作文'}[genre]
    return f'请写一篇题为《{title}》的{name}。'
def main():
    p=argparse.ArgumentParser();p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True);args=p.parse_args()
    assert sha(INPUT.read_bytes())==SHA
    source=rows(INPUT);authored={}
    for path in HERE.glob('authored-contexts*.jsonl'):
        for a in rows(path):
            assert a['sequence'] not in authored;authored[a['sequence']]=a
    forbidden=json.loads((ROOT/'out/course-expansion-20261203/composition-inputs.json').read_text(encoding='utf-8'))['forbidden_entities']
    labels=['【对话】','【作文】','【解题】','【推理】','【工具】','【推导】'];out=[]
    for n in range(args.start,args.end+1):
        d=source[n-1];a=authored[n];assert d['sequence']==n and sha(d['body'])==d['body_sha256']
        evidence=[]
        for quote in a['evidence']:
            hits=[m.start() for m in re.finditer(re.escape(quote),d['body'])];assert hits,(n,quote)
            evidence.append(dict(quote=quote,occurrences=[dict(start=s,end=s+len(quote)) for s in hits]))
        variants=[]
        for variant,q in [('open_title',generic(d,a)),('grounded_context',a['specific_query'])]:
            assert q and not any(s in q for s in labels+forbidden),(n,q)
            variants.append(dict(query_id=f"{d['original_work_id']}-natural-{variant}-v1",variant=variant,final_query=q,final_query_sha256=sha(q),
                open_request_allows_other_valid_works=variant=='open_title',literal_body_evidence=evidence if variant=='grounded_context' else [],
                query_review_pass=False,independent_full_body_query_review_required=True))
        out.append(dict(sequence=n,document_id=d['document_id'],original_work_id=d['original_work_id'],parent_document_id=d['original_work_id'],body=d['body'],body_sha256=d['body_sha256'],
            source_full_input=d,source_full_input_sha256=sha(can(d)),source_input_file_sha256=SHA,
            grade=d['grade'],grade_basis='source reading/writing target; not protagonist age',genre=d['genre'],artifact_scope=d['artifact_scope'],title=d['title'],split=d['split'],
            query_variants=variants,author='Codex /root/essay_scale AI; full-body authoring, not independent review of own queries',author_full_body_read=True,
            author_source_body_not_changed=True,query_review_pass=False,selected_variant=None,exposure_policy='pending root freeze; alternative queries for one parent do not create new works',
            same_query_group_policy='Group duplicates for reporting; do not delete works or change packer policy',training_ready=False,deployment=False))
    file=HERE/f'queries-{args.start:03}-{args.end:03}.candidate.jsonl'
    with file.open('x',encoding='utf-8',newline='\n') as f:f.write(''.join(can(d)+'\n' for d in out))
    print(can(dict(path=str(file.relative_to(ROOT)),parents=len(out),query_variants=2*len(out),sha256=sha(file.read_bytes()),query_review_pass=False)))
if __name__=='__main__':main()
