"""Cover the four frozen persona facts with natural supervised anchors."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import unicodedata


REPO = Path(__file__).resolve().parents[1]
COURSE = REPO/'out/elementary-core-optimization-20261205-v1'
REFERENCE = REPO/'out/elementary-training-prep-20261204-v1/reference'
PERSONA_SHA = '14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51'
MANIFEST_SHA = '54c14b44e979f0d8d46e8c0c778c4f1c17be7e4499e0a3ac0c4e440fc7b020a2'
QUESTIONS = {
    'father': (
        '我在填你的家人信息，父亲姓名这一栏该怎么写？', '如果给你爸爸写封信，收信人写谁？',
        '我只问你的爸爸，他的姓名能写给我看吗？', '用一句话说说你父亲的名字吧。',
        '我忘了你爸爸名字怎么拼，能再拼一次吗？', '假如要把你父亲的名字写在明信片上，应该写什么？',
        '不问你自己的姓名，我想知道你父亲的姓名。', '请把你爸爸的名字按原来的拼法写出来。',
    ),
    'name': (
        '你在这段对话里用的是什么名字？', '朋友问起跟我聊天的是谁，我该告诉他什么姓名？',
        '如果要在你的笔记本上写名字，应该写哪几个字？', '把你的全名说一下吧。',
        '你介绍自己的时候，通常说自己叫什么？', '我记一下，跟我说话的小兔有个什么名字？',
        '这不是在问我。你自己的名字怎么写？', '介绍一下你自己，先告诉我你的名字。',
    ),
    'city': (
        '你上小学的地方是哪一座城市？', '你平时在什么城市读书？',
        '我在地图上找一下，你学校所在的城市叫什么？', '我只问学校所在的城市，可以告诉我吗？',
        '如果我想来你读书的那座城市，应该去哪里？', '和我说说你上学的城市名字。',
        '填学校地址时，城市这一栏你填哪里？', '我问的是在哪座城市上学，不是几年级哟。',
    ),
    'grade': (
        '你现在小学的年级是多少？', '你所在的年级，写到作业本上应该怎么写？',
        '我只问年级，你是小学哪一级的学生？', '别人问到你的学段和年级，你会怎么回答？',
        '告诉我你在小学的第几个年级吧。', '如果作业要求填你的年级，你会怎么填？',
        '不用说城市，只说你在小学读的年级。', '你小学现在读到哪个年级了呀？',
    ),
}
ANSWERS = {'father':'我爸爸叫{value}。','name':'我叫{value}。','city':'我在{value}上小学。','grade':'我读小学{value}。'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def question_key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).strip() if not c.isspace() and not unicodedata.category(c).startswith('P'))


def messages(path):
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            yield json.loads(line)['messages']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    persona_path=REFERENCE/'persona.json'
    course_manifest=COURSE/'package/manifest.training.json'
    if sha(persona_path)!=PERSONA_SHA or sha(course_manifest)!=MANIFEST_SHA:
        raise ValueError('frozen persona or course changed')
    persona=json.loads(persona_path.read_bytes())
    manifest=json.loads(course_manifest.read_bytes())
    vocabulary=set(json.loads((REFERENCE/'vocabulary.json').read_bytes()))
    expected={question_key(q) for qs in QUESTIONS.values() for q in qs}
    if len(expected)!=32:
        raise ValueError('anchor prompts are not unique')
    by_split={'train':[],'opened-dev':[]}
    hits=set()
    source_audit={}
    for name, pool in manifest['pools'].items():
        path=REPO/'out'/pool['path'].removeprefix('/root/autodl-tmp/')
        if sha(path)!=pool['sha256']:
            raise ValueError(f'existing source changed: {name}')
        counters=Counter()
        for conversation in messages(path):
            counters['rows']+=1
            for m in conversation:
                text=m['content']
                if m['role']=='assistant':
                    for key,value in persona.items():
                        if value.casefold() in text.casefold():
                            counters[key]+=1
                if m['role']=='user':
                    query=question_key(text)
                    if query in expected:
                        hits.add((name,query))
        if counters['rows']!=pool['rows']:
            raise ValueError(f'row count disagrees with frozen manifest: {name}')
        source_audit[name]=dict(counters)
    retention=REPO/'out/elementary-training-prep-20261204-v1/evaluation/retention'
    for path in sorted(retention.glob('*.generalization.jsonl')):
        for conversation in messages(path):
            for m in conversation:
                if m['role']=='user' and question_key(m['content']) in expected:
                    hits.add((path.name,question_key(m['content'])))
    if hits:
        raise ValueError(f'anchor questions collide with frozen train or evaluated prompts: {sorted(hits)}')
    sys.path.insert(0,str(COURSE/'scripts'))
    from train_comprehensive_course import encode_dialog, persona_prefix
    from core_literal_slots import with_literal_slots
    encoder={char:index+2 for index,char in enumerate(json.loads((REFERENCE/'vocabulary.json').read_bytes()))}
    prefix=persona_prefix(persona)
    for key,questions in QUESTIONS.items():
        value=persona[key]
        response=ANSWERS[key].format(value=value)
        start=response.index(value)
        fact='fixed-persona:'+key
        for i,query in enumerate(questions):
            split='train' if i<6 else 'opened-dev'
            span=dict(message_index=1,start=start,end=start+len(value))
            row=dict(schema='tinygpt-course-row-v1',id=f'{fact}:{i}',capability='dialogue',subject='persona',
                     category='grounded_assistant_identity',format='direct',
                     messages=[dict(role='user',content=query),dict(role='assistant',content=response)],
                     answer=value,answer_spans=[span],critical_span_contract='literal-slots-v1',critical_spans=[span],
                     source_document_id=fact,fact_id=fact,split=split,source_origin_class='new',
                     quality_status='verified_against_frozen_persona',metadata=dict(critical_values=[value],learning_kind='memory'),
                     provenance=dict(method='authored_natural_requests_with_literal_persona',persona_sha256=PERSONA_SHA),
                     training_ready=False,deployment=False)
            if not set(query+response)<=vocabulary:
                raise ValueError(f'vocabulary gap: {sorted(set(query+response)-vocabulary)}')
            with_literal_slots(lambda _: None)(row)
            ids,mask,aux,stop=encode_dialog(row,encoder,prefix)
            if [ids[pos] for pos in aux]!=[encoder[c] for c in value] or stop!=[len(ids)-2,len(ids)-1] or not all(mask[pos] for pos in aux+stop):
                raise ValueError('actual encoder did not preserve the complete persona slot or stop')
            by_split[split].append(row)
    args.out.mkdir(exist_ok=False)
    output={}
    for split,data in by_split.items():
        path=args.out/f'{split}.jsonl'
        with path.open('x',encoding='utf-8') as stream:
            for item in data:
                stream.write(json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n')
        output[split]=dict(name=path.name,rows=len(data),sha256=sha(path))
    report=dict(persona_sha256=PERSONA_SHA,course_manifest_sha256=MANIFEST_SHA,prior_actual_target_occurrences_by_pool=source_audit,
                files=output,unique_facts=4,train_and_dev_share_same_four_facts=True,prompt_collisions=0,
                authority='Natural role-specific recall of four facts. This is not learning general dialogue, and multiple phrasings are not new factual content.',
                training_ready=False,deployment=False,student_updates=0)
    with (args.out/'manifest.json').open('x',encoding='utf-8') as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(out=str(args.out),files=output,previous_father_assistant_messages=sum(x.get('father',0) for x in source_audit.values())),ensure_ascii=False))


if __name__=='__main__':
    main()
