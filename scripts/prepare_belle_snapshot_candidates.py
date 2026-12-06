"""Local partial-source inventory and conservative candidates; never approval.

No network, model, held-content display, runtime routing or frozen-source edits.
Whole original parsed messages are retained next to explicit codec derivations.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import freeze_belle_viewer as f
from prompt_contract import TASK_LABELS
from train_comprehensive_course import encode_dialog,persona_prefix

ROOT=Path(__file__).resolve().parents[1]
MARKERS=re.compile(r'(?m)^[\t ]*(Human|Assistant)[\t ]*[:：][\t ]*')
CHILD='学校 上学 同学 老师 作业 课堂 课间 学习 读书 阅读 课文 故事 童话 动物 小猫 小狗 小鸟 兔子 蝴蝶 花朵 树叶 春天 夏天 秋天 冬天 公园 操场 游戏 画画 绘画 唱歌 跳舞 运动 足球 篮球 乒乓球 羽毛球 跳绳 跑步 游泳 蔬菜 水果 苹果 香蕉 早餐 午餐 晚餐 礼貌 朋友 帮助 分享 开心 难过 害怕 勇敢 生日 节日 春节 中秋 端午 环保 垃圾 节约 太阳 月亮 星星 地球 大自然 爸爸 妈妈 家人 家务 玩具'.split()
ADULT='股票 基金 贷款 投资 税务 法律 起诉 诊断 处方 治疗 怀孕 性爱 色情 自杀 赌博 区块链 编程 代码 API 算法 神经网络 微积分 线性代数 大学 公司 老板 客户 简历 面试 商业 减肥 恋爱 男朋友 女朋友 结婚 婚姻 心理咨询 宗教 信仰 营销 企业 经济 医疗 减脂 赚钱'.split()
IDENTITY=re.compile(r'我叫|我的名字(?:是|叫)|我今年.{0,4}岁|我爸爸|我妈妈|我的孩子|我老公|我老婆|作为(?:一名|一个)?(?:AI|人工智能|语言模型)|我是(?:AI|人工智能|语言模型)|ChatGPT|OpenAI|已经(?:帮你|为你)(?:发送|预订|打开|购买)')
LIVE='今天天气 实时 最新消息 现在几点 帮我打开 帮我发送 替我预订 帮我预订'.split()
MATH=re.compile(r'\d\s*[+＋×*÷/=<>＜＞]\s*\d|(?:计算|算出|求解|解方程|面积|周长|分数|小数|乘法|除法|加法|减法|几元|多少元)')
KNOWLEDGE=re.compile(r'(?:什么是|是什么|为什么会|如何形成|谁发明|哪个国家|历史上|光合作用|太阳系|朝代|首都|成语的意思|怎么发音|拼音|背诵|作者是谁)')


def parse(raw):
    if raw['input'].strip():raise ValueError('nonempty_input')
    text=raw['instruction'].replace('\r\n','\n').strip();matches=list(MARKERS.finditer(text))
    if not matches or text[:matches[0].start()].strip():raise ValueError('role_parse')
    ms=[]
    for i,m in enumerate(matches):
        role='user' if m[1]=='Human' else 'assistant';end=matches[i+1].start() if i+1<len(matches) else len(text)
        content=text[m.end():end].strip()
        if i==len(matches)-1 and role=='assistant' and not content:continue
        if not content or role!=('assistant' if len(ms)%2 else 'user'):raise ValueError('role_alternation')
        ms.append(dict(role=role,content=content))
    if len(ms)%2!=1 or not raw['output'].strip():raise ValueError('last_user')
    ms.append(dict(role='assistant',content=raw['output'].replace('\r\n','\n').strip()))
    return ms


def singleline(messages):
    result=[];changes=[]
    for i,m in enumerate(messages):
        # Explicit derived whitespace-only edit, not an assertion of equivalent
        # list/poetry/table meaning. Such layout needs independent review.
        text=re.sub(r'[\r\n]+',' ',m['content'])
        result.append(dict(role=m['role'],content=text))
        if text!=m['content']:changes.append(dict(message_index=i,before_sha256=f.rowsha(m['content']),after_sha256=f.rowsha(text),operation='replace_newline_runs_with_one_space',requires_semantic_layout_review=True))
    return result,changes


def classify(ms,held):
    text='\n'.join(m['content'] for m in ms);user='\n'.join(m['content'] for m in ms[::2]);reasons=[]
    if len(ms)<4:reasons.append('not_multiturn')
    if any(label in text for label in TASK_LABELS):reasons.append('task_marker')
    if any(name in text for name in held):reasons.append('held_name')
    if any(x in text for x in ADULT):reasons.append('adult_or_professional_topic_candidate')
    if any(IDENTITY.search(m['content']) for m in ms[1::2]):reasons.append('assistant_identity_claim')
    if any(x in text for x in LIVE):reasons.append('live_or_unavailable_action')
    if any(x in text for x in ('\ufffd','```','http://','https://','<script','<html')):reasons.append('markup_or_encoding')
    answers=[re.sub(r'\s+','',m['content']) for m in ms[1::2]]
    if any(len(a)>=12 and answers.count(a)>1 for a in answers):reasons.append('repeated_long_assistant')
    han=sum('\u4e00'<=c<='\u9fff' for c in text);letters=sum(c.isalpha() for c in text)
    if not letters or han/letters<.65:reasons.append('non_chinese_majority')
    if not any(x in text for x in CHILD):reasons.append('child_topic_not_established')
    scope='math_review' if MATH.search(user) else 'knowledge_review' if KNOWLEDGE.search(user) else 'dialogue_review'
    return scope,reasons


def encode(ms,prefix,old_vocab):
    chars=set(prefix+'问：答：\n'+''.join(m['content'] for m in ms));vocab=list(old_vocab)+sorted(chars-set(old_vocab));encoder={c:i+2 for i,c in enumerate(vocab)}
    ids,mask,_,_=encode_dialog(dict(messages=ms),encoder,prefix)
    return ids,mask


def write_rows(path,rows):
    with path.open('x',encoding='utf-8') as stream:
        for row in rows:stream.write(f.canonical(row)+'\n')


def run(plan_path,snapshot,out,old_source_dir,vocab_path,persona_path,held_path):
    plan_path,snapshot,out,old_source_dir,vocab_path,persona_path,held_path=map(Path,(plan_path,snapshot,out,old_source_dir,vocab_path,persona_path,held_path))
    out.mkdir(parents=True,exist_ok=False);started=f.now();plan=json.loads(plan_path.read_text());reference=json.loads((snapshot/'reference.json').read_text())
    if f.sha(plan_path)!=reference['plan_sha256']:raise ValueError('source plan drift')
    old_proof=f.verify_old_page_exclusion(plan,old_source_dir)
    records=[];inventory=[];missing=[];attempts=[];pages=[];headers_present=Counter();retry_headers=[];attempt_status=Counter()
    for offset in plan['offsets']:
        directory=snapshot/'pages'/f'{offset:09d}';marker=directory/'page.json'
        for path in sorted(directory.glob('attempt-*.meta.json')):
            meta=json.loads(path.read_text());bound=dict(meta,meta_path=str(path.resolve()),meta_sha256=f.sha(path));attempts.append(bound);attempt_status[str(meta.get('http_status','network_error'))]+=1
            if 'body' in meta:
                for name,key in [(meta['body'],'body_sha256'),(meta['headers'],'headers_sha256'),(meta['body'].replace('.body','.headers.txt'),'headers_text_sha256')]:
                    if f.sha(directory/name)!=meta[key]:raise ValueError('HTTP evidence drift')
            if meta.get('http_status')==429:
                headers=json.loads((directory/meta['headers']).read_text());headers_present.update(k.lower() for k,v in headers)
                special={k:v for k,v in headers if any(x in k.lower() for x in ('retry','ratelimit','rate-limit','reset'))}
                retry_headers.append(dict(offset=offset,attempt=meta['attempt'],headers=special,body_sha256=meta['body_sha256'],body_path=str((directory/meta['body']).resolve())))
        if not marker.exists():missing.append(offset);continue
        meta=json.loads(marker.read_text());body=directory/meta['body'];headers=json.loads((directory/meta['headers']).read_text())
        if f.sha(body)!=meta['body_sha256'] or f.sha(directory/meta['headers'])!=meta['headers_sha256']:raise ValueError('complete page drift')
        entries=f.validate_page(plan,offset,meta['http_status'],headers,body.read_bytes());pages.append(dict(offset=offset,page_meta_sha256=f.sha(marker),body_sha256=meta['body_sha256'],headers_sha256=meta['headers_sha256']))
        for entry in entries:
            raw=entry['row'];r=dict(source_row_zero_based=entry['row_idx'],page_offset=offset,source_row_sha256=f.rowsha(raw),row=raw);records.append(r)
            inventory.append(dict(source_row_zero_based=entry['row_idx'],source_row_sha256=r['source_row_sha256'],field_characters={k:len(v) for k,v in raw.items()}))
    if len({r['source_row_zero_based'] for r in records})!=len(records):raise ValueError('duplicate source row')
    for name,rows in [('records.source.jsonl',records),('row-inventory.jsonl',inventory),('http-attempts.jsonl',attempts),('rate-limit-evidence.jsonl',retry_headers)]:write_rows(out/name,rows)
    source_manifest=dict(started_at=started,finished_at=f.now(),plan_sha256=f.sha(plan_path),freezer_code_sha256=reference['freezer_code_sha256'],inventory_code_sha256=f.sha(__file__),source_revision=plan['source_revision_required'],
       identity='NEW official /rows partial snapshot; original990MB file SHA NOT verified',planned_pages=len(plan['offsets']),complete_pages=len(pages),completed_rows=len(records),all_planned_pages_complete=not missing,missing_offsets=missing,pages=pages,
       old_exclusion=old_proof,http_status_attempt_counts=dict(attempt_status),rate_limit_response_header_fields=dict(headers_present),rate_limit_retry_reset_fields_present=any(r['headers'] for r in retry_headers),
       semantic_approval=False,training_ready=False,deployment=False,files={n:f.sha(out/n) for n in ['records.source.jsonl','row-inventory.jsonl','http-attempts.jsonl','rate-limit-evidence.jsonl']})
    f.create_json(out/'source-manifest.json',source_manifest)
    # Holdout source messages are ONLY hashed by program; never displayed,
    # semantically inspected or used to generate candidates/teacher prompts.
    old_indices=set();old_hashes=set();old_groups=set()
    for name in plan['old_source_files']:
        for line in (old_source_dir/name).open(encoding='utf-8'):
            r=json.loads(line);old_indices.add(r['source_row_zero_based']);old_hashes.add(f.rowsha(r['messages']));old_groups.add(r['conversation_group'])
    vocab=json.loads(vocab_path.read_text(encoding='utf-8-sig'));vocab=vocab.get('vocabulary') if isinstance(vocab,dict) else vocab;vocab=list(vocab)
    persona=json.loads(persona_path.read_text(encoding='utf-8-sig'));prefix=persona_prefix(persona);held=json.loads(held_path.read_text(encoding='utf-8'))
    if len(set(held))!=640:raise ValueError('need fixed640 entity guard')
    scans=[];candidates=[];quarantine=[];seen=set();all_chars=set(prefix+'问：答：\n');counts=Counter();turns=Counter();scope_counts=Counter();max_inputs=0
    for r in records:
        base={k:v for k,v in r.items() if k!='row'};scan=dict(base);reasons=[]
        try:ms=parse(r['row'])
        except ValueError as error:scan.update(disposition='excluded',reasons=[str(error)]);scans.append(scan);counts[str(error)]+=1;continue
        group=hashlib.sha256((re.sub(r'\s+','',ms[0]['content'])+'\x00'+re.sub(r'\s+','',ms[1]['content'])).encode()).hexdigest();digest=f.rowsha(ms);turns[len(ms)//2]+=1
        scope,reasons=classify(ms,held);derived,changes=singleline(ms);scan.update(turns=len(ms)//2,parsed_messages_sha256=digest,conversation_group=group,scope=scope,content_characters=sum(len(m['content']) for m in ms),max_message_characters=max(len(m['content']) for m in ms),multiline_messages=sum('\n' in m['content'] or '\r' in m['content'] for m in ms),user_state_claim_present=any(re.search(r'我叫|我的名字|我爸爸|我妈妈',m['content']) for m in ms[::2]))
        if r['source_row_zero_based'] in old_indices or digest in old_hashes or group in old_groups:reasons.append('historical_row_or_dialogue_overlap')
        if digest in seen:reasons.append('duplicate_complete_dialogue')
        seen.add(digest)
        if not any(label in ''.join(m['content'] for m in ms) for label in TASK_LABELS):
            ids,mask=encode(derived,prefix,vocab);scan.update(encoded_input_tokens=len(ids)-1,supervised_tokens=sum(mask),new_characters_vs_original=len(set(''.join(m['content'] for m in derived))-set(vocab)))
            if len(ids)-1>2048:reasons.append('context_exceeds2048')
        scan.update(disposition='excluded' if reasons else scope,reasons=reasons);scans.append(scan);counts.update(reasons or [scope]);scope_counts[scope]+=1
        if reasons:continue
        candidate=dict(id='belle-page-'+digest[:24],category=scope,source='BelleGroup/multiturn_chat_0.8M',source_revision=plan['source_revision_required'],**base,source_document_id='belle-row-'+str(r['source_row_zero_based']),fact_id='belle-conversation-'+group,conversation_group=group,messages=derived,original_messages=ms,original_messages_sha256=digest,codec_whitespace_edits=changes,turns=len(ms)//2,review_status='automatic_candidate_NOT_content_pass',training_ready=False,deployment=False)
        candidates.append(candidate);all_chars.update(''.join(m['content'] for m in derived));max_inputs=max(max_inputs,scan['encoded_input_tokens'])
    joint=vocab+sorted(all_chars-set(vocab));encoder={c:i+2 for i,c in enumerate(joint)}
    for r in candidates:
        ids,mask,_,_=encode_dialog(r,encoder,prefix);r.update(codec_ids_sha256=f.rowsha(ids),codec_mask_sha256=f.rowsha(list(mask)),encoded_input_tokens=len(ids)-1,supervised_tokens=sum(mask))
    write_rows(out/'scan.jsonl',scans);write_rows(out/'candidates.all-scopes.jsonl',candidates)
    for scope in ('dialogue_review','math_review','knowledge_review'):write_rows(out/(scope+'.candidate.jsonl'),[r for r in candidates if r['category']==scope])
    f.create_json(out/'prospective-vocabulary.json',dict(vocabulary=''.join(joint),old_ids_unchanged=True,old_characters=len(vocab),appended_characters=len(joint)-len(vocab),character_sources='candidate actual messages + unchanged persona + Go dialog boundary characters',student_migration_completed=False))
    report=dict(source_manifest_sha256=f.sha(out/'source-manifest.json'),started_at=started,finished_at=f.now(),script_sha256=f.sha(__file__),source_rows=len(records),parsed_turn_distribution=dict(turns),parsed_pre_gate_scope_counts=dict(scope_counts),gate_reason_counts=dict(counts),candidate_rows=len(candidates),candidate_scope_counts=dict(Counter(r['category'] for r in candidates)),candidate_turn_distribution=dict(Counter(r['turns'] for r in candidates)),candidate_semantic_characters=sum(sum(len(m['content']) for m in r['messages']) for r in candidates),candidate_supervised_tokens=sum(r['supervised_tokens'] for r in candidates),candidate_max_encoded_inputs=max_inputs,candidates_with_whitespace_derivation=sum(bool(r['codec_whitespace_edits']) for r in candidates),candidates_with_message_over100=sum(max(len(m['content']) for m in r['messages'])>100 for r in candidates),candidates_over_old300char_limit=sum(sum(len(m['content']) for m in r['messages'])>300 for r in candidates),user_state_candidates=sum(any(re.search(r'我叫|我的名字|我爸爸|我妈妈',m['content']) for m in r['messages'][::2]) for r in candidates),historical_source_messages_only_programmatically_hashed=True,reference_vocab_sha256=f.sha(vocab_path),reference_persona_sha256=f.sha(persona_path),held640_sha256=f.sha(held_path),encoder_sha256=f.sha(ROOT/'scripts/train_comprehensive_course.py'),go_encoder_sha256=f.sha(ROOT/'internal/data/dialog.go'),encoding_scope='prospective append-only character vocabulary; context2048; no student migration/training',license='GPL-3.0; upstream research-only restriction retained',semantic_quality_pass=False,training_ready=False,deployment=False,limitations=['partial76/200 pages is not complete20k random sample','keyword screening is preliminary; every candidate needs full content/history/state/persona review','followup words/role alternation do not prove history-dependent correctness','newline whitespace edits require layout review; originals retained','all held rows only metadata/hash processed; no body printed or teacher use','historical/page/group/exact-hash exclusions do not guarantee paraphrase separation'],files={p.name:f.sha(p) for p in out.iterdir() if p.is_file()})
    f.create_json(out/'candidate-manifest.json',report);print(json.dumps({k:report[k] for k in ['source_rows','candidate_rows','candidate_scope_counts','candidate_turn_distribution','candidate_semantic_characters','finished_at']},ensure_ascii=False));return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ('plan','snapshot','out','old-source-dir','vocab','persona','held-names'):ap.add_argument('--'+arg,type=Path,required=True)
    a=ap.parse_args();run(a.plan,a.snapshot,a.out,a.old_source_dir,a.vocab,a.persona,a.held_names)
