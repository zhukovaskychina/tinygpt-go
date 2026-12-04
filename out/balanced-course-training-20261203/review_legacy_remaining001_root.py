import pathlib,json,hashlib,difflib,collections
B=pathlib.Path('data/balanced-writing-v1/legacy-remaining-batch001-local-editor-v1');P=B/'frozen-full20-v1/candidates.actual.local-only.jsonl';F=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();H=lambda s:hashlib.sha256(s.encode()).hexdigest();C=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
assert F(P)=='f7be27ea906d116283caf03f6ae70b0a0ed35faa7d244435fd626ad56e755eb1'
A=[json.loads(l) for l in P.read_text(encoding='utf-8').splitlines()]
notes={
'legacy-0002':('accept','三个孩子性别、次序、哥姐先会球球后会、妈妈最后下水和结尾保留；水里好玩属拟人童话，不当儿童水上知识金标。'),
'legacy-0003':('accept','误踢/拒道歉/回家后打听/得知对方腿伤/再道歉结友完整；腿伤由角色说，不证明医学诊断，保原可乐/一小时。'),
'legacy-0009':('minor_format','动作与原来先拖后扫均保留；新增我就发现了冒号后又自言自语地说的组合拗口，改清叙述发现与说话边界后再审，未因儿童独处爬凳增新安全门。'),
'legacy-0010':('hold_source_clarity','河边找水找不到却去对岸并最后装水，找饮水/容器/地点未讲清，源含混非编辑擅改。叶荡河、西瓜船为幻想不判物理错；忠实校对接受但课程清楚性待核。'),
'legacy-0012':('accept','保小男孩/变纸壳人/怪物和魔法/避龙路线/助人结尾；独眼已瞎可为外观，未擅补另一眼；一孔石桥合法。'),
'legacy-0014':('accept','赶走嘲讽者/求老虎王/众鸟羽毛/道歉结友顺序保持；羽毛魔法不作生物常识，没强改原外貌价值观。'),
'legacy-0016':('accept','车第一人称同伴抱怨与我喜欢的对照、颜色品牌和结尾保留；品牌明显错字校正不是新增广告知识认证。'),
'legacy-0017':('hold_source_clarity','完整原/新已读。早上放学可上午课结束，梦醒后仍幻想世界不判逻辑不可能。角色不吃食物却吃草词义未清，课程语义待核；结尾动物说话仅幻想叙述不作自然知识金标。'),
'legacy-0019':('accept','蛇作桥、首猎人装袋、小兔通报救援、象拔树、第二猎人再救保持；夸张幻想不重写成现实承重题。'),
'legacy-0022':('accept','补想字使单蚁未搬动清楚；两军团各能抬但不能运远、后合力成功不冲突；石作金牌及抛起接住保原。'),
'legacy-0023':('accept','三花名朋友/安琪/次日生日/粉发卡/晚归/妈妈和解原结尾全保；母亲都是爱我们的属原叙述观点不作普遍事实验收。')}
assert len(A)==len(notes)==11
out=[]
for line,x in enumerate(A,1):
 before=x['original_body'];after=x['body_raw'];assert H(before)==x['original_body_sha256'] and H(after)==x['body_raw_sha256'];s=before
 for op in x['operations']:
  assert H(s)==op['before_body_sha256'];i=op['apply_current_offset'];assert s[i:i+len(op['before'])]==op['before'];s=s[:i]+op['after']+s[i+len(op['before']):];assert H(s)==op['after_body_sha256']
 assert s==after
 for op in reversed(x['operations']):
  i=op['apply_current_offset'];assert s[i:i+len(op['after'])]==op['after'];s=s[:i]+op['before']+s[i+len(op['after']):]
 assert s==before
 assert x['full_unified_diff']==''.join(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),fromfile='exact-legacy-original',tofile='local-faithful-copyedit-candidate'))
 ip=pathlib.Path(x['source_index_file']);assert F(ip)==x['source_index_sha256'];indexrow=json.loads(ip.read_text(encoding='utf-8').splitlines()[x['source_index_line_one_based']-1]);assert H(C(indexrow))==x['source_index_row_canonical_sha256']
 d,n=notes[x['parent_document_id']];out.append(dict(parent_document_id=x['parent_document_id'],source_candidate_file=str(P),source_candidate_sha256=F(P),source_candidate_line=line,source_candidate_row_canonical_sha256=H(C(x)),full_source_candidate=x,actual_entire_original_and_current_body_read=True,all_original_to_current_operations_forward_reverse_verified=True,faithful_copyedit_changes_accepted=True,current_body_decision=d,reason=n,reviewer='root AI non-editor; not human/expert/blind',source_grade=x['source_grade'],new_parent_count=0,local_only=True,not_for_gpu_or_external_upload=True,final_course_admission_pass=False,training_ready=False,deployment=False))
D=B/'root-independent11-local-v1';D.mkdir();rp=D/'reviews.actual11.local-only.jsonl';rp.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf-8');s=dict(actual_full_original_current_read=11,faithful_copyedits_accepted=11,current_body_decisions=dict(collections.Counter(x['current_body_decision'] for x in out)),receipt_sha256=F(rp),source_sha256=F(P),local_only=True,formal_training_ready=0,new_parents=0);(D/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(s,ensure_ascii=False))
