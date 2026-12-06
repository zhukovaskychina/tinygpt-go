"""Mechanical admission only. Does not certify the truth of teacher facts."""
import hashlib,json,re
LABELS=('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()
def question_key(value):return re.sub(r'[\s，。！？、；：,.!?;:“”"‘’\'（）()]','',value)
def admit(raw,finish,forbidden):
    if finish!='eos':raise ValueError('truncated')
    value=json.loads(raw)
    if not isinstance(value,dict) or set(value)!={'question','answer'}:raise ValueError('JSON keys')
    if any(not isinstance(v,str) or not v.strip() for v in value.values()):raise ValueError('empty/nonstring')
    q,a=[re.sub(r'\s+',' ',value[k]).strip() for k in ('question','answer')]
    if not 10<=len(q)<=180 or not 15<=len(a)<=260 or not 45<=len(q)+len(a)<=400:raise ValueError('length')
    if any(x in q+a for x in LABELS+('<think>','</think>','```')):raise ValueError('marker')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',q+a):raise ValueError('control')
    if forbidden.search(q+a):raise ValueError('held name')
    if re.search('如图|看图|上文|上述|前文|下列选项|根据图片|读完这篇课文',q):raise ValueError('external context')
    if re.search('现任|最新排名|今天的天气|今天的日期|实时|股票价格',q):raise ValueError('time dependent')
    if re.search('感冒|发烧|用药|剂量|传染病|诊断|急救',q+a):raise ValueError('outside nonmedical scope')
    return [{'role':'user','content':q},{'role':'assistant','content':a}]

def parse_card(text):
    if "</think>" not in text:raise ValueError("missing native thinking boundary")
    final=text.split("</think>",1)[1].strip()
    value=json.loads(final)
    if not isinstance(value,list) or len(value)!=8:raise ValueError("card requires eight QA objects")
    return final,value
