"""Read-only partial-pool impossibility proof; not a selected training recipe."""
import pathlib,json,hashlib,math,datetime
R=pathlib.Path('data/rule-expansion-v1/inventory-v2');manifest=json.loads((R/'manifest.json').read_text(encoding='utf-8'));E=pathlib.Path('data/balanced-writing-v1/current-writing-version-ledger-v3/rows.current-candidates.actual.jsonl');entries={}
for pool,p,q,expected in [('essay',E,40,None),('math',R/'math.train.jsonl',24,manifest['files']['math.train.jsonl']),('reasoning',R/'reasoning.train.jsonl',16,manifest['files']['reasoning.train.jsonl'])]:
 h=hashlib.sha256();n=content=0
 with p.open('rb') as f:
  for raw in f:
   h.update(raw)
   if not raw.strip():continue
   x=json.loads(raw);n+=1;content+=sum(len(m['content']) for m in x['messages'])
 sha=h.hexdigest()
 if expected:assert n==expected['rows'] and sha==expected['sha256'] and content==expected['content_characters']
 else:assert n==3725 and sha=='657308e766a86e957ccfb4135a5da98dc55203d0e8b8ca9ca8d02bf6a3862a0e'
 entries[pool]=dict(path=str(p),sha256=sha,actual_rows=n,actual_message_characters=content,quota_per_update_at_batch200=q,one_to_two_visit_steps=[math.ceil(n/q),2*n//q]);print(pool,n,content,entries[pool]['one_to_two_visit_steps'],flush=True)
lo=max(x['one_to_two_visit_steps'][0] for x in entries.values());hi=min(x['one_to_two_visit_steps'][1] for x in entries.values());assert lo>hi
m=dict(checked_at=datetime.datetime.now().astimezone().isoformat(),scope='only three actual pools; proof of no common budget for the full inventories, not final quality or source selection',pools=entries,feasible_steps=[lo,hi],common_finite_budget_exists=False,essay_bound_max_updates=hi,maximum_math_visits_at_essay_bound=hi*24,maximum_reasoning_visits_at_essay_bound=hi*16,all_other_pools_and_actual_model_parameter_budget_not_approved=True,current_recipe_frozen=False,training_ready=False,deployment=False)
D=pathlib.Path('out/balanced-course-training-20261203/current-finite-quota-feasibility-audit-v1');D.mkdir();(D/'audit.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(m,ensure_ascii=False),flush=True)
