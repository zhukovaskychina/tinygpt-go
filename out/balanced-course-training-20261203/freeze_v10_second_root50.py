import json, pathlib, hashlib, collections
B=pathlib.Path('data/balanced-writing-v1/body-batch-v10')
P=pathlib.Path('out/balanced-course-training-20261203/root-v10-second-last50-review-notes.json')
n=json.loads(P.read_text(encoding='utf-8'))
last={591:['minor','ASCII闭引号需规范，其余黑板一菜与实际行动一致。'],592:['accept','明确幻想中无脚仍可有手爪，居所代住户为文学转喻，不硬判物理冲突。'],593:['minor','两次问候的具体引语未给，须明确为读者想象而非冒称原文逐字引语。'],594:['accept','比较兄妹不同视角并保留是否和解未知；一致文学展开不当封闭证据提取通过。'],595:['minor','灰路目光的确切引语未给，改为读者从材料想象的画面。'],596:['minor','问题要求熟悉气味却只写摸绿萝；可联系盆土气味。原少年照顾薄荷不能改成忽视、邻居借叶不能直接变作促长原因。'],597:['minor','仅问题不符：反复翻看未写，改推荐把名字夹进日常账本动作；正文不改。'],598:['minor','船已在远处可见，末未来才出现视野与保证终会到的措辞需保持未知到岸。'],599:['minor','同笔换芯继续用却空笔身入抽屉状态冲突；把读者喜欢新家具与给定人物区分，不硬判所有钢笔无笔芯。'],600:['minor','掰种子改分种子；依据只用已给分与种，未来发芽明确为想象，非已发生证据。']}
for k,v in last.items():
 assert str(k) not in n['notes'];n['notes'][str(k)]=v;n['actual_full_pair_read_sequences'].append(k)
assert n['actual_full_pair_read_sequences']==list(range(551,601))
P.write_text(json.dumps(n,ensure_ascii=False,indent=2),encoding='utf-8')
src=pathlib.Path(n['source']);H=lambda s:hashlib.sha256(s.encode()).hexdigest()
assert hashlib.sha256(src.read_bytes()).hexdigest()==n['source_sha256']
rows=[json.loads(l) for l in src.read_text(encoding='utf-8').splitlines()];out=[]
for x in rows:
 k=x['sequence'];d,note=n['notes'][str(k)];assert H(x['body_raw'])==x['body_raw_sha256'] and H(x['question'])==x['question_sha256']
 out.append(dict(sequence=k,parent_document_id=x['parent_document_id'],source_input_file=str(src),source_input_sha256=n['source_sha256'],question=x['question'],question_sha256=x['question_sha256'],body_raw=x['body_raw'],body_raw_sha256=x['body_raw_sha256'],derived_single_paragraph_sha256=x['derived_single_paragraph_sha256'],decision=d,reason=note,body_decision='accept' if d=='accept' or k==597 else d,query_decision='minor' if k==597 else ('accept' if d=='accept' else 'pending edited body joint review'),full_question_body_card_read=True,reviewer='root AI independent of teacher and card/query author; not human/blind',source_card_all_details_pass=None,format_stop_observed=x['raw']['finish_reason'],content_pass_not_implied_by_eos=True,training_ready=False,deployment=False,new_parent_count=0))
D=B/'551-600-root-joint-independent-v1';D.mkdir();f=D/'reviews.actual50.joint.jsonl';f.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8')
counts=dict(collections.Counter(x['decision'] for x in out));assert counts=={'minor':25,'accept':23,'quarantine':2},counts
(D/'summary.json').write_text(json.dumps(dict(counts=counts,source_sha256=n['source_sha256'],receipt_sha256=hashlib.sha256(f.read_bytes()).hexdigest(),actual_full_read_pairs=50,training_ready=False),indent=2),encoding='utf-8');print(counts,hashlib.sha256(f.read_bytes()).hexdigest())
