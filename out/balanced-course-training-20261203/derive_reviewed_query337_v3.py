"""Materialize reviewed wording only; never certify a complete training corpus."""
from pathlib import Path
import collections
import hashlib
import json

ROOT = Path.cwd()
BASE = ROOT / 'data/balanced-writing-v1'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(t): return hashlib.sha256(t.encode()).hexdigest()
def read(p): return list(map(json.loads, Path(p).read_text(encoding='utf-8').splitlines()))
def write(p, rows):
    with Path(p).open('x', encoding='utf-8', newline='\n') as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n')

source = BASE/'final-query-authoring337-final-v2/queries.actual337.candidate.jsonl'
assert sha(source) == 'd37e623620f2915bf665a5b817a000edddd6cd4083b251841c3a04790cd7fa9c'
parents = read(source)
assert len(parents) == len({r['parent_document_id'] for r in parents}) == 337
comp = BASE/'final-query-authoring337-final-v2-independent200-v1/reviews.actual200.jsonl'
legacy = BASE/'final-query-independent-201-337-legacy-v1/variants.actual274.reviews.jsonl'
third = BASE/'query-body-corrections-independent-essay-scale-v1/reviews.actual6.jsonl'
assert sha(comp) == '8649b2e0f76c15eae7916f7c20935bbef10e57f18add44f5e4f93e506be098fd'
assert sha(legacy) == 'e5f2827e39bb39cc9311020417b39a961d595f828a6271110fe5a2b54c6d3aba'
assert sha(third) == '3998901bd4db0f09846e1c1c43722788d23b8602d29c7d5b1c5db844dd38f3cd'
approvals = {}
for r in read(comp):
    for v in r['verdicts']:
        if v['decision'] == 'accepted':
            approvals[r['parent_document_id'],v['variant'],v['query_sha256'],r['body_sha256']] = str(comp.relative_to(ROOT))
for r in read(legacy):
    if r['query_review_pass']:
        approvals[r['parent_document_id'],r['variant'],r['final_query_sha256'],r['body_sha256']] = str(legacy.relative_to(ROOT))

fixes = BASE/'query-body-root-local-corrections-v1'
changes = {}
for r in read(fixes/'queries6.candidate.jsonl'):
    changes[r['sequence'],r['variant']] = r
r190 = read(fixes/'query190.candidate.jsonl')[0]
changes[190,'open_title'] = r190
third_rows = read(third)
assert {r['sequence'] for r in third_rows} == {12,25,40,93,122,190}
for r in third_rows:
    assert r['query_review_pass'] and not r['authored_current_root_query_correction']
    match = [v for (seq,_),v in changes.items() if seq == r['sequence'] and v['final_query_sha256'] == r['final_query_sha256']]
    assert len(match) == 1 and match[0]['body_sha256'] == r['body_sha256']
    variant = next(var for (seq,var),v in changes.items() if seq == r['sequence'] and v['final_query_sha256'] == r['final_query_sha256'])
    approvals[r['parent_document_id'],variant,r['final_query_sha256'],r['body_sha256']] = str(third.relative_to(ROOT))

new_reviews = BASE/'query-body-root-local-corrections-independent-v1'
fix265 = next(r for r in read(new_reviews/'queries6.reviews.jsonl') if r['sequence'] == 265)
assert fix265['independent_new_wording_decision'] == 'accepted' and not fix265['reviewer_was_prior_suggested_wording_author']
c = fix265['candidate']
approvals[c['parent_document_id'],c['variant'],c['final_query_sha256'],c['body_sha256']] = str((new_reviews/'queries6.reviews.jsonl').relative_to(ROOT))
review324 = json.loads((new_reviews/'body324.full-review.json').read_text(encoding='utf-8'))
new324 = read(fixes/'body324.candidate.jsonl')[0]
assert review324['source_candidate'] == new324 and review324['body_decision'] == 'accepted'
assert review324['independent_of_editor_root'] and review324['title_decision'] == 'accepted'
for v in new324['query_variants']:
    assert review324['variant_decisions'][v['variant']] == 'accepted'
    approvals[new324['parent_document_id'],v['variant'],v['final_query_sha256'],new324['body_sha256']] = str((new_reviews/'body324.full-review.json').relative_to(ROOT))

names_source = ROOT/'out/course-expansion-20261203/composition-inputs.json'
names = json.loads(names_source.read_text(encoding='utf-8'))['forbidden_entities']
assert len(names) == 640
markers = ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
out = BASE/'query-fit-reviewed337-v3'
out.mkdir(exist_ok=False)
rows = []; registry = []; changed_queries = 0; changed_bodies = 0
for r in parents:
    seq = r['sequence']; body = r['body']; title = r['title']
    assert digest(body) == r['body_sha256']
    variants = json.loads(json.dumps(r['query_variants']))
    if seq == 324:
        body = new324['body']; title = new324['title']; variants = new324['query_variants']; changed_bodies += 1
    if seq == 25: title = '调整信封口'
    if seq == 122: title = '山间小路'
    current = []
    for v in variants:
        var = v['variant']; q = changes.get((seq,var),{}).get('final_query',v['final_query'])
        old = next(x for x in r['query_variants'] if x['variant'] == var)
        changed_queries += q != old['final_query']
        key = r['parent_document_id'],var,digest(q),digest(body)
        assert key in approvals, key
        assert not any(t in q or t in body for t in markers)
        assert not any(n in q or n in body for n in names)
        assert '\n' not in body and '\r' not in body
        identifier = r['parent_document_id']+'-queryfit-v3-'+var
        rec = dict(id=identifier, capability='essay', source_work_id=r['parent_document_id'],
                   original_work_id=r['original_work_id'], grade=r['grade'], genre=r['genre'],
                   artifact_scope_original_declared=r['artifact_scope'], split=r['split'], title=title,
                   source_title=r['title'], variant=var,
                   messages=[dict(role='user',content=q),dict(role='assistant',content=body)],
                   body_sha256=digest(body), query_sha256=digest(q),
                   query_fit_independently_reviewed=True, approval_receipt=approvals[key],
                   body_new_edit=seq==324, complete_document_certified=False if seq==190 else None,
                   complete_works_eligible=False if seq==190 else None,
                   training_ready=False, deployment=False,
                   purpose='Reviewed query/body pairing only; global course selection/encoding/exposure gates pending')
        rows.append(rec); current.append(dict(id=identifier,variant=var,query=q,query_sha256=digest(q),approval=approvals[key]))
    registry.append(dict(parent_document_id=r['parent_document_id'], sequence=seq, grade=r['grade'],
                         original_scope=r['artifact_scope'], title=title, body_sha256=digest(body),
                         source_body_sha256=r['body_sha256'], split=r['split'], query_variants=current,
                         complete_document_certified=False if seq==190 else None,
                         training_ready=False))
assert len(rows) == 674 and changed_queries == 8 and changed_bodies == 1
write(out/'pairs.actual674.reviewed-candidate.jsonl', rows)
write(out/'parents.actual337.registry.jsonl', registry)
groups = collections.defaultdict(list)
for r in rows: groups[r['query_sha256']].append(r['id'])
inputs = [source,comp,legacy,third,fixes/'queries6.candidate.jsonl',fixes/'query190.candidate.jsonl',
          fixes/'body324.candidate.jsonl',new_reviews/'queries6.reviews.jsonl',new_reviews/'body324.full-review.json',names_source]
manifest = dict(source_files={str(p.relative_to(ROOT)):sha(p) for p in inputs}, parents=337,
                alternative_query_rows=674, actual_model_input_task_marker_hits=0,held640_hits=0,
                changed_queries=8,changed_bodies=1,metadata_titles_changed=3,
                split_parents=dict(collections.Counter(r['split'] for r in registry)),
                duplicate_question_groups=[ids for ids in groups.values() if len(ids)>1],
                generic_multiple_valid_works_not_factual_conflicts=True,
                unique_source_prose_characters=sum(len(r['messages'][1]['content']) for r in rows[::2]),
                alternative_rows_are_not_new_works=True, selected_exposure_not_frozen=True,
                source190_body_characters=len(next(r for r in parents if r['sequence']==190)['body']),
                source190_stays_construction_isolated=True, formal_training_ready=False,
                student_training_performed=False, deployment=False,
                builder_sha256=sha(__file__),artifacts={p.name:sha(p) for p in out.iterdir() if p.is_file()})
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(manifest,ensure_ascii=False))
