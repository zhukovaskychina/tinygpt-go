"""Freeze a deterministic train-only stratified sample, no teacher calls."""
import hashlib
import json
import random
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/knowledge-course-v4/train.jsonl'
MANIFEST=SOURCE.parent/'manifest.json'
EXPECTED='9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32'
PRIOR=ROOT/'data/science-review-pilot-v1/independent-review-v2/reviews.actual47.jsonl'
PRIOR_SHA='e01049d1c77f69dbaddd36932a6e60bf02694110beb91a0fc847c50fe6135f67'
OUT=ROOT/'data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1'

def sha(value):return hashlib.sha256(value if isinstance(value,bytes) else value.encode()).hexdigest()
def canon(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def rows(path):return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

def main():
 assert not OUT.exists(),'new batch only'
 assert sha(SOURCE.read_bytes())==EXPECTED
 manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
 assert manifest['files']['train.jsonl']['sha256']==EXPECTED
 source=rows(SOURCE);assert len(source)==5445
 prior=rows(PRIOR);assert sha(PRIOR.read_bytes())==PRIOR_SHA
 strata=defaultdict(list)
 for line,row in enumerate(source,1):
  assert row['split']=='train' and row['category']=='csq_science'
  assert row['gold_option_text']==row['source_options'][row['gold_index']]
  strata[(row['grade'],row['science_subject'])].append((line,row))
 assert len(strata)==24
 quotas={key:min(4,len(values)) for key,values in strata.items()}
 remaining=100-sum(quotas.values())
 # Balanced coverage first; remaining7 go to the seven largest strata. This is
 # a coverage sample, not a prevalence-weighted estimate of full-corpus quality.
 for key in sorted(strata,key=lambda k:(-len(strata[k]),k))[:remaining]:quotas[key]+=1
 assert sum(quotas.values())==100
 rng=random.Random(20261204);selected=[]
 for key in sorted(strata):
  chosen=rng.sample(strata[key],quotas[key])
  for line,row in sorted(chosen,key=lambda pair:pair[0]):
   digest=sha(canon(row));matches=[];possible=[]
   for idx,old in enumerate(prior,1):
    if old['source_row_sha256']==digest:
     assert old['question']==row['source_question']
     assert [option['text'] for option in old['options']]==row['source_options']
     matches.append(dict(file=str(PRIOR.relative_to(ROOT)),file_sha256=PRIOR_SHA,line=idx,canonical_row_sha256=sha(canon(old)),prior_decision=old['decision'],prior_independent_expected_option=old['independent_expected_option'],exact_question_options_and_source_row_match=True))
    elif old['job_id'].endswith(row['id']):possible.append(dict(file=str(PRIOR.relative_to(ROOT)),line=idx,identity_only_not_exact_SHA=True))
   selected.append(dict(sample_position=len(selected)+1,source_file=str(SOURCE.relative_to(ROOT)),source_file_sha256=EXPECTED,
                        source_line_one_based=line,source_row_canonical_sha256=digest,source_question_id=row['id'],
                        source_document_id=row['document_id'],source_grade=row['grade'],source_subject=row['science_subject'],
                        source_topic=row['topic'],source_split='train',stratum=f"grade{key[0]}|{key[1]}",
                        full_source_row=row,prior_exact47_review_evidence=matches,prior_ID_only_possible_matches=possible,
                        newly_opened_by_this_sampling=True,blind_holdout=False,
                        source_answer_visible_to_CPU_reviewer=True,source_thought_is_audit_only_not_truth_evidence=True,
                        teacher_calls_in_this_task=0,is_frozen_official_test=False,
                        independent_content_review_complete=False,training_ready=False,deployment=False))
 assert len(selected)==len({r['source_document_id'] for r in selected})==len({r['source_question_id'] for r in selected})==100
 OUT.mkdir(parents=True)
 p=OUT/'sample.actual100.source-index.jsonl'
 with p.open('x',encoding='utf-8',newline='\n') as f:
  for row in selected:f.write(canon(row)+'\n')
 summary=dict(seed=20261204,source_train_sha256=EXPECTED,source_manifest_sha256=sha(MANIFEST.read_bytes()),
              source_rows=5445,selected_unique_questions=100,source_split='train',opened_dev_test_not_read_or_changed=True,
              allocation_policy='Each of24 actual grade/subject cells gets min(4,n); remaining7 to seven largest source cells. Stable sorted cells; random.Random(seed).sample within each; no answer-driven filtering.',
              population_by_stratum={f'grade{k[0]}|{k[1]}':len(v) for k,v in sorted(strata.items())},
              sample_by_stratum={f'grade{k[0]}|{k[1]}':quotas[k] for k in sorted(strata)},
              grade_counts=dict(Counter(str(r['source_grade']) for r in selected)),
              subject_counts=dict(Counter(r['source_subject'] for r in selected)),
              prior_exact47_review_overlap=sum(bool(r['prior_exact47_review_evidence']) for r in selected),
              sample_index_sha256=sha(p.read_bytes()),blind_holdout=False,source_answers_visible=True,
              semantic_or_expert_approval_not_created_by_sampling=True,teacher_calls=0,training_ready=False,deployment=False,
              finished_at=datetime.now().astimezone().isoformat())
 with (OUT/'sampling.manifest.json').open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
