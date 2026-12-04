"""Read-only reproducible review; writes only this review directory."""
import collections
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import build_knowledge_course as builder


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run():
    root=ROOT/'data/knowledge-course-v1'
    manifest=json.loads((root/'manifest.json').read_text(encoding='utf8'))
    rows=[json.loads(line) for split in ('train','opened-dev','sealed') for line in (root/(split+'.jsonl')).open(encoding='utf8')]
    direct=[r for r in rows if r['format']=='direct']
    groups=collections.defaultdict(list);documents=collections.defaultdict(set)
    errors=[];duplicate_options=[];multiple_explicit=[];judgment_final_conflicts=[]
    for r in rows:
        documents[r['document_id']].add(r['split'])
        p,a=[m['content'] for m in r['messages']]
        if [m['role'] for m in r['messages']]!=['user','assistant']:errors.append([r['id'],'roles'])
        if '\n' in p+a or '\r' in p+a:errors.append([r['id'],'linebreak'])
        if r['question_type']=='判断题':expected=('正确。','错误。')[r['gold_index']]
        else:expected=chr(65+r['gold_index'])+'。'
        if r['format']=='explanation':expected+=r['source_thought_audit_only']
        if a!=expected:errors.append([r['id'],'actual_answer_disagrees_with_recorded_source'])
        if r['format']!='direct':continue
        q=re.sub(r'[\s，。！？：:,.!?、;；（）()“”\"\u3000]','',r['source_question'])
        opts=tuple(sorted(re.sub(r'\s+','',x) for x in r['source_options']))
        groups[q,opts].append(r)
        if len(r['source_options'])!=len(set(r['source_options'])):duplicate_options.append(r)
        thought=r['source_thought_audit_only'];judgment=r['question_type']=='判断题'
        claims=re.findall(r'(?:正确)?答案(?:应该是|应该为|应为|应选|是|为|选)\s*[：:]?\s*([^。；！?\n]+)',thought)
        indices=[]
        for claim in claims:
            index=builder.conclusion_index('正确答案是'+claim+'。',r['source_options'],judgment)
            if index is not None:indices.append(index)
        if len(set(indices))>1:multiple_explicit.append(r)
        if judgment and indices and indices[-1]!=r['gold_index']:judgment_final_conflicts.append(r)
    near_leaks=[v for v in groups.values() if len({r['split'] for r in v})>1]
    mutation={'年级':'3年级','任务':'判断题','题目':'地球是恒星。','选项':['Yes','No'],'答案':0,
              '解题思路':'这种说法是正确的。但是最终正确答案是No。','主题':'地球与宇宙科学'}
    admitted,reason=builder.admit(mutation,'mutation-conflicting-final-answer')
    choice={'年级':'3年级','任务':'选择题','题目':'哪个选项是10？','选项':['1','10'],'答案':0,
            '解题思路':'正确答案是100。','主题':'物质科学'}
    numeric=builder.admit(choice,'mutation-numeric-prefix')
    curated=[json.loads(l) for l in (ROOT/'data/curated-knowledge-v1/train.jsonl').open(encoding='utf8')]
    memory=[json.loads(l) for l in (ROOT/'data/curated-knowledge-v1/eval.memory.jsonl').open(encoding='utf8')]
    ids={'csq-5104-explain','csq-6151-explain'}
    paths=[ROOT/'scripts/build_knowledge_course.py',ROOT/'scripts/test_build_knowledge_course.py',ROOT/'scripts/build_curated_knowledge.py',root/'manifest.json',ROOT/'data/course-expansion-sources-v1/csq/CSQ_V1.5.json']
    output={'reviewed_at':datetime.now().astimezone().isoformat(),'files_sha256':{str(p.relative_to(ROOT)):sha(p) for p in paths},
        'initial_builder_sha256_from_frozen_manifest':'22afebb681f815cf26cfa7865c40b99a864f0f13610c1ed1cc4865ccbd879077',
        'rows':len(rows),'source_questions':len(direct),'file_hashes_match_manifest':{n:sha(root/n)==v['sha256'] for n,v in manifest['files'].items()},
        'exact_document_crosssplit_overlaps':sum(len(s)>1 for s in documents.values()),'actual_output_field_errors':errors,
        'normalized_question_unordered_option_crosssplit_groups':near_leaks,
        'mutation_judgment_final_conflict':{'raw':mutation,'admitted':admitted,'reason':reason},
        'mutation_numeric_option_prefix':{'raw':choice,'admitted':numeric[0],'reason':numeric[1]},
        'actual_multiple_explicit_indices':multiple_explicit,'actual_final_explicit_judgment_conflicts':judgment_final_conflicts,
        'duplicate_option_text':duplicate_options,'actual_semantic_error_examples':[r for r in rows if r['id'] in ids],
        'curated':{'facts':len(curated),'memory_eval_rows':len(memory),'referenced_rows':sum(bool(r['references']) for r in curated),
                   'all_eval_documents_trained':all(r['document_id'] in {t['document_id'] for t in curated} for r in memory),
                   'science_cards':[r for r in curated if r['topic'] in ('water','space')]},
        'primary_fact_check_sources':[
            'https://openstax.org/books/university-physics-volume-1/pages/14-4-archimedes-principle-and-buoyancy',
            'https://spaceplace.nasa.gov/seasons/en/','https://spaceplace.nasa.gov/moon-phases/en/',
            'https://www.usgs.gov/water-science-school/science/condensation-and-water-cycle'],
        'source_split_provenance_limit':'Frozen CSQ JSON has no split field. Repository tree at pinned commit has no split files, while README mentions 80/10/10. Hash repartition does not establish exclusion of an upstream official test.'}
    dest=Path(__file__).with_name('independent-audit.json')
    if dest.exists():raise FileExistsError(dest)
    dest.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'rows':len(rows),'near_duplicate_crosssplit_groups':len(near_leaks),'output_field_errors':len(errors),
                      'judgment_conflict_admitted':admitted is not None,'numeric_prefix_rejected':numeric[0] is None,
                      'actual_judgment_final_conflicts':len(judgment_final_conflicts),'duplicate_option_rows':len(duplicate_options),
                      'curated_facts':len(curated)},ensure_ascii=False))


if __name__=='__main__':run()
