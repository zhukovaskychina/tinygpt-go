"""Freeze new AI adjudication receipts; never modify the two source essays."""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / 'data/balanced-writing-v1/body-batch-v9/first100-full-review-input-v1/all100.full-review.input.jsonl'
EXPECTED = 'e428ec56cb2aaa864a6ff782ca3137e98f17063240afa154b936e6d120858af8'

def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def sha(x):
    return hashlib.sha256(x).hexdigest()

def objsha(x):
    return sha(canon(x).encode())

REFERENCES = [
    {'id': 'yamaha_curve_care', 'url': 'https://www.yamaha.com/en/musical_instrument_guide/violin/maintenance/maintenance004.html', 'accessed_date': '2026-12-04', 'kind': 'instrument_manufacturer_primary', 'used_claims': ['弓毛张力与弓杆曲度、弹性有关；不用时放松弓毛。', '护理时不要用手指碰弓毛；弓杆上会附着松香粉。'], 'limits': '网页以小提琴为题；不据此声称已验证特定大提琴弓的全部结构、所有技法或白烟的实际成分。'},
    {'id': 'yamaha_frog', 'url': 'https://www.yamaha.com/en/musical_instrument_guide/violin/trivia/trivia020.html', 'accessed_date': '2026-12-04', 'kind': 'instrument_manufacturer_primary', 'used_claims': ['持弓处附近有调节弓毛张力的滑动弓根部件frog。'], 'limits': '结合曲度护理资料，否定把弓杆中段曲度直接解释为贴合手掌；不据此精确鉴定稿中金属箍是什么。'},
    {'id': 'yamaha_white_rosin', 'url': 'https://www.yamaha.com/en/musical_instrument_guide/violin/mechanism/mechanism003.html', 'accessed_date': '2026-12-04', 'kind': 'instrument_manufacturer_primary', 'used_claims': ['松香摩擦可产生白色粉末，用于弓毛与琴弦之间的摩擦。'], 'limits': '支持白色粉尘的可行解释，不证明本虚构场景确有可见烟缕，不把粉末等同燃烧烟。'},
    {'id': 'yamaha_adjust_screw', 'url': 'https://hub.yamaha.com/music-educators/instruments/strings-instruments/general-care-for-your-stringed-instrument/', 'accessed_date': '2026-12-04', 'kind': 'instrument_manufacturer_primary', 'used_claims': ['底部螺丝调节弓毛张力；弦乐弓需保留正常曲度。'], 'limits': '稿中金属箍未提供图像或更具体位置，不能直接断定它就是ferrule，也不能确定作者准确指向螺丝。'},
]

# Every nonwhitespace source sentence is preserved below by exact offsets.
JUDGMENTS = {
 53: [
  ('可用', '现实人物话语', '“我们三个”可指三个孩子，不要求把老师计入孩子的“我们”；人数少与体验课源意图一致。', []),
  ('可用', '现实动作', '害羞的小动作，没有新增与源冲突的身份事实。', []),
  ('可用', '现实动作/位置省略', '拍身后幕布本身可成立；下文声音透幕并未明确人物全程定点，不能把省略移动判成穿幕矛盾。', []),
  ('可用但可澄清', '人物逗趣/有歧义的修辞', '可读作空场让影偶更显眼、安慰孩子的逗趣话；不是独立光学讲解。若把“才大”抽取成观众数量决定投影尺寸的科学命题则不成立，本写人语境不据此硬判科学错。', []),
  ('可用', '话语方式', '低声与后文可听见不矛盾。', []),
  ('事实待核但不可据此硬错', '影偶操纵的具体技法', '关节活动、耳朵抖动可成立。未提供影偶构造，不能断言一捏必然实现全部动作，也不能仅因未写操纵杆就判不可能。此为具体虚构课堂描写，不作专业技法教学事实。', []),
  ('明确需改（格式）/舞台读法可成立', '混用闭引号；舞台扮演与比喻', '原文像这样……后为ASCII双引号U+0022，并非字面反斜杠，需局部规范。一直是驴形道具，老师可用它示范马儿跑，且“仿佛”明确标示想象，不足以断言道具身份实际变马；为可读性可交代用驴偶示范，但不是必须把所有驴/马统一为同一物种的事实修复。“前腿高后腿低”可为此处舞台姿势，不作所有真实马匹奔跑的规律。', []),
  ('可用', '授课行为/可成立的位置省略', '动作配口诀呈现投入；声音透幕可成立。此前未锁定老师从未走到幕布另一侧，不补造空间矛盾。', []),
  ('可用', '口语夸张', '孩子说没人看可指观众太少，不能单凭与开头三人并存就判事实冲突。', []),
  ('可用', '人物动作与比喻', '眼睛弯成月牙是常见比喻，戏台唱完为投入的表达。', []),
  ('可用', '假设/拟人夸张', '“哪怕”引导假设，把星星当观众不声称现实有星星坐在椅子上。', []),
  ('可用', '影偶表演/修辞', '末段仍称“驴”，支持同一影偶扮演读法；空荡、热闹为观众少与表演生动的对照。', []),
 ],
 65: [
  ('事实待核（术语）/课堂规则可用', '调节部位与课堂许可', '只有老师能拧是本课的操作许可，符合不让孩子自行拧动，不是全世界只有老师能调整。尾端确有调节螺丝；“金属箍”指何部件不明，不强行认定ferrule，也不作为已准确鉴定部位。建议后续编辑改为中性尾端调节部位或核清名称。', ['yamaha_adjust_screw']),
  ('可用', '持有人与观察', '老师允许观察，琴弓托在掌心不等于孩子拧调节部位；别碰针对尾端，可与托住弓杆并存。', []),
  ('可用', '表面观察/比喻', '木色、触感、光滑是虚构特定弓观察；小蛇明示比喻，不当生物事实。', []),
  ('明确需改（无据设计用途）', '现实构造的因果解释', '“那是为了”明示设计目的，不是仅写好像。弓杆中段曲度与张力、弹性有关，持弓处在弓根附近；不能给小学生断言中段弧度是为了贴合手掌。最小处理可只保留可观察弧度，或另核真实用途；本次不编辑。', ['yamaha_curve_care', 'yamaha_frog']),
  ('可用', '特定物件的光色观察', '银灰近透明是光线观感，无须因一般弓毛常浅色就判此观察必假；绷直与弓杆有曲度可以共存。', []),
  ('可用', '明示比喻', '军队、琴弦均用仿佛/像，不声称弓毛就是金属琴弦。', []),
  ('可用', '持有转移', '明确由老师拿起，与先前掌心观察衔接。', []),
  ('明确需改（格式）；建议局部修护理示范', '教师触弓毛的示范行为/声音比喻', '嘶——后的ASCII双引号不匹配中文开引号，需格式修。手指拨弓毛并非物理不可能，但厂家明确护理中避免手指触毛；在本篇正面教师示范中不宜不加说明地当正常护理动作。建议去掉此不必要示范，不把它报告成做不到的动作或孩子自行拧动。嘶声与芦苇是声音描摹，不作精密声学判断。', ['yamaha_curve_care']),
  ('可用', '拉奏动作', '弓毛接弦后运动发声可成立；手腕一抖不是完整演奏教程，不因动作描写简略硬判错误。', []),
  ('可用', '课堂话语/比喻', '声音诞生的地方指示发声接触处，不等于声能凭空生成的物理学断言。', []),
  ('可用', '声音感受/比喻', '温暖、溪水、填满教室是感受与修辞。', []),
  ('可用', '视点动作', '观察弓随老师动作起伏，不提供可判错误的技术参数。', []),
  ('事实待核/不据此硬判燃烧', '未说明成分的白色视觉现象', '原句没有写发热、着火或燃烧；松香白粉和飞散粉尘提供可行解释，不能仅见“白烟”便判弓弦摩擦燃烧。另一方面原文未明写像烟的松香粉，不能反过来当作已确证的粉尘事实。若要科普准确可澄清为粉末/烟似粉尘；不要求删除全部声音修辞。', ['yamaha_white_rosin', 'yamaha_curve_care']),
  ('可用', '结束动作', '停半空再落下有先后顺序，无同时静止/下落的矛盾。', []),
  ('事实待核（修辞与因果混合）', '人物拟人话语而非已验证保养知识', '“岁月的油脂”可为旧物包浆/相处熟悉的拟人话语；所以顺手并未宣称声音更好，不能直接升级成油脂改善声学的神奇功效。但“它的木头吸饱了…所以”又有物质因果读法，未有证据验证，不能作为琴弓保养机制放行。可改成陪伴多年用惯了的主观手感，非必须通篇删文学。现保留疑点，不宣称已证伪或已证实。', []),
  ('可用但衔接可澄清', '可成立的动作省略', '孩子收手可能是收回观看时伸出的手或不再靠近调节部位，未声称老师手中弓已回到孩子手里；缺少伸手动作可微调流畅度，不足以证明物品瞬移或孩子已经拧动。', []),
  ('可用', '拟人收尾', '仿佛、等待、唤醒木头里歌声明显文学收束；不把它当木头存储真实歌曲的科学主张。', []),
 ],
}

assert sha(SOURCE.read_bytes()) == EXPECTED
all_rows = [json.loads(s) for s in SOURCE.read_text(encoding='utf-8').splitlines()]
receipts = []
for row in all_rows:
    seq = row['sequence']
    if seq not in JUDGMENTS:
        continue
    job, raw, body = row['job'], row['raw'], row['body_raw']
    assert sha(body.encode()) == row['body_raw_sha256']
    assert body == raw['raw_text']
    assert objsha(job) == raw['job_sha256']
    assert objsha({'system': job['system'], 'prompt': job['prompt']}) == raw['input_sha256']
    for key, hash_key, payload, identifier in [('source_jobs_file','source_jobs_file_sha256',job,'id'), ('source_raw_file','source_raw_file_sha256',raw,'job_id')]:
        path = ROOT / row[key]
        assert sha(path.read_bytes()) == row[hash_key]
        matches = [x for x in map(json.loads, path.read_text(encoding='utf-8').splitlines()) if x[identifier] == job['id']]
        assert len(matches) == 1 and matches[0] == payload
    spans = list(re.finditer(r'[^。！？]+[。！？][”’]?|[^。！？]+$', body))
    assert len(spans) == len(JUDGMENTS[seq])
    assert ''.join(m.group() for m in spans) == body
    sentences = []
    for i, (m, (verdict, kind, reason, refs)) in enumerate(zip(spans, JUDGMENTS[seq]), 1):
        sentences.append({'sentence_index': i, 'source_start': m.start(), 'source_end': m.end(), 'quote': m.group(), 'verdict': verdict, 'claim_kind': kind, 'reason': reason, 'reference_ids': refs})
    receipts.append({
        'sequence': seq, 'parent_document_id': job['metadata']['original_work_id'], 'source_title': job['metadata']['title'],
        'grade': job['metadata']['grade'], 'genre': job['metadata']['genre'], 'artifact_scope': job['metadata']['artifact_scope'],
        'reviewer': 'legacy_review AI independent adjudicator; not human expert', 'not_read_root_original051_075_verdict': True,
        'reviewed_at': datetime.now().astimezone().isoformat(), 'source_input_file': str(SOURCE.relative_to(ROOT)), 'source_input_sha256': EXPECTED,
        'source_input_row_sha256': objsha(row), 'body_raw_sha256': row['body_raw_sha256'],
        'source_job_sha256': objsha(job), 'source_model_input_sha256': raw['input_sha256'],
        'source_raw_record_sha256': objsha(raw), 'source_raw_file': row['source_raw_file'], 'source_raw_file_sha256': row['source_raw_file_sha256'],
        'source_jobs_file': row['source_jobs_file'], 'source_jobs_file_sha256': row['source_jobs_file_sha256'],
        'source_job': job, 'source_raw_record': raw, 'body_raw': body,
        'overall_verdict': '原作语义可用；格式待局部规范' if seq == 53 else '明确需改（无据构造用途）；另有格式小修及事实待核',
        'original_semantic_verdict': 'accept' if seq == 53 else 'minor_revision',
        'format_only_issue_is_not_semantic_failure': True,
        'semantic_summary': '未发现必须按物品/角色矛盾或科学错隔离整篇的确证。空场、星星、骏马舞台想象均有可成立读法。' if seq == 53 else '中段曲度为了贴合手掌属于明确无据构造用途解释。白烟和岁月油脂不能径判燃烧/神奇声学；仍需澄清或有据局部修，不能以文学豁免全部实指因果。',
        'source_contract_note': '原卡要求我提问后让影偶转身；实际先转身后问累不累，问后跳动。属于源细节顺序偏离，不构成现实机制错误；如严格执行原卡需局部重排，不在本任务改稿。' if seq == 53 else '老师掌握操作，孩子未自行拧动；无图片输入缺失。源卡只描写外形与拉弦声音，不应新增无据构造用途；教师拨弓毛可成立但作为正面示范与护理建议不符。',
        'literal_ascii_quote_count': body.count('"'), 'literal_backslash_count': body.count('\\'),
        'all_nonwhitespace_sentences_reviewed': True, 'sentence_reviews': sentences,
        'references': REFERENCES if seq == 65 else [],
        'candidate_edited': False, 'source_unchanged': True, 'training_ready': False, 'deployment': False,
        'independent_work_count_increment': 0,
    })

assert [r['sequence'] for r in receipts] == [53,65]
path = OUT / 'adjudications.actual2.jsonl'
with path.open('x', encoding='utf-8', newline='\n') as f:
    for row in receipts:
        f.write(canon(row) + '\n')
manifest = {'source_file_sha256': EXPECTED, 'adjudications': 2, 'sentences_reviewed': sum(len(x['sentence_reviews']) for x in receipts), 'receipt_sha256': sha(path.read_bytes()), 'original_semantic_counts': {'accept': 1, 'minor_revision': 1}, 'source_files_verified': True, 'original_root_verdict_read': False, 'edits': 0, 'new_works': 0, 'training_ready': False, 'deployment': False, 'conclusion': '53原作语义可用，ASCII引号仅格式待修，不按光学或道具变种硬拒；65明确用途解释需局部改，粉尘/比喻疑点单列不武断。'}
with (OUT / 'manifest.json').open('x', encoding='utf-8', newline='\n') as f:
    f.write(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(manifest, ensure_ascii=False))
