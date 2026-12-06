"""Freeze actually full-read original joint reviews; no semantic auto-rater."""
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from review_writing_v8_last76 import sha, tsha, dig, rows, canon, write, CRITERIA, CODES
from review_writing_v13_11511200_notes import NOTES
from prompt_contract import TASK_LABELS

INPUT = Path('data/balanced-writing-v1/body-batch-v13/1101-1200-paired-review-input-v1/last50.paired-review.input.jsonl')
EXPECTED = '267f8c553892551bb52f1e243ccbfec759a9f5d47abf420d61a60b61974ffde7'
OUT = Path('data/balanced-writing-v1/body-batch-v13/1151-1200-legacy-joint-independent-v1')
PAIR = ('natural_unlabelled_question', 'topic_title_supported', 'genre_purpose_scope_supported',
        'given_fields_and_status_match', 'reading_material_and_roles_match', 'no_missing_required_input_or_false_premise')


def main():
    assert not OUT.exists()
    assert sha(INPUT) == EXPECTED
    data = rows(INPUT)
    assert [r['sequence'] for r in data] == list(range(1151, 1201)) == list(NOTES)
    caches, source_hashes = {}, {}
    heldpath = Path('data/balanced-writing-v1/plan/forbidden_entities.json')
    held = json.loads(heldpath.read_text(encoding='utf8'))
    assert len(held) == 640
    cards_path = Path('data/balanced-writing-v1/body-batch-v13/1101-1200-frozen-v1/cards.actual100.jsonl')
    cards = {r['id']: r for r in rows(cards_path)}
    source_hashes[str(cards_path)] = sha(cards_path)
    for r in data:
        for kind, key in [('jobs', 'id'), ('raw', 'job_id')]:
            p = Path(r['source_' + kind + '_file'])
            if str(p) not in caches:
                assert sha(p) == r['source_' + kind + '_file_sha256']
                caches[str(p)] = {v[key]: v for v in rows(p)}
                source_hashes[str(p)] = sha(p)
            assert source_hashes[str(p)] == r['source_' + kind + '_file_sha256']
        assert caches[r['source_jobs_file']][r['job']['id']] == r['job']
        assert caches[r['source_raw_file']][r['job']['id']] == r['raw']
        assert dig(r['job']) == r['raw']['job_sha256']
        assert dig(dict(system=r['job']['system'], prompt=r['job']['prompt'])) == r['raw']['input_sha256']
        assert r['body_raw'] == r['raw']['raw_text']
        assert tsha(r['body_raw']) == r['body_raw_sha256'] == r['raw_body_sha256']
        assert ''.join(r['body_raw'].splitlines()) == r['derived_single_paragraph_body']
        assert tsha(r['derived_single_paragraph_body']) == r['derived_single_paragraph_sha256']
        assert r['proposed_messages'] == [dict(role='user', content=r['question']), dict(role='assistant', content=r['derived_single_paragraph_body'])]
        assert tsha(r['question']) == r['question_sha256']
        qp = Path(r['source_question_file'])
        if str(qp) not in caches:
            assert sha(qp) == r['source_question_file_sha256']
            caches[str(qp)] = {v['parent_document_id']: v for v in rows(qp)}
            source_hashes[str(qp)] = sha(qp)
        assert caches[str(qp)][r['parent_document_id']] == r['full_proposed_question_record']
        assert r['question'] == r['full_proposed_question_record']['final_question']
        card = cards[r['job']['metadata']['source_card_id']]
        assert dig(card) == r['job']['metadata']['source_card_sha256']
        for key in ('grade', 'genre', 'artifact_scope', 'content_brief', 'reflection_approach', 'original_work_id'):
            assert card[key] == r['job']['metadata'][key]
        assert r['parent_document_id'] == r['job']['metadata']['original_work_id']
        assert r['raw']['finish_reason'] == 'eos'
        assert r['raw']['observed_stop_token_id'] in r['raw']['effective_eos_token_ids']
        assert r['raw']['completion_tokens'] < r['job']['max_new_tokens']
        assert '\r' not in r['body_raw'] + r['question']
        assert not any(t in r['body_raw'] + r['question'] for t in TASK_LABELS)
        assert not any(n in r['body_raw'] + r['question'] for n in held)
    OUT.mkdir()
    result = []
    for r in data:
        seq = r['sequence']; m = r['job']['metadata']
        decision, reason, quotes, dimensions, pair_issues, coverage = NOTES[seq]
        checks = {k: True for k in CRITERIA}
        issues = {}
        for code in dimensions:
            uncertain = code.startswith('UNVERIFIED:')
            key = CODES[code.split(':')[-1]]
            checks[key] = None if uncertain else False
            issues[key] = ('UNVERIFIED: ' if uncertain else '') + reason
        pair = {k: k not in pair_issues for k in PAIR}
        evidence = []
        for quote in quotes:
            pos = r['body_raw'].find(quote)
            assert pos >= 0, (seq, quote)
            evidence.append(dict(quote=quote, start=pos, end=pos + len(quote)))
        if decision == 'accept':
            assert all(v is True for v in checks.values()) and all(pair.values())
        result.append(dict(sequence=seq, parent_document_id=r['parent_document_id'], job_id=r['job']['id'],
                           title=m['title'], source_grade=m['grade'], source_genre=m['genre'], source_scope=m['artifact_scope'],
                           actual_genre='读后感范例' if m['reflection_approach'] else m['genre'],
                           actual_scope=m['artifact_scope'], decision=decision,
                           body_review=dict(checks=checks, issues=issues, observation=reason, evidence=evidence,
                                            source_card_coverage_note=coverage or '已读实际job brief及当前题文；未逐槽覆盖不自动否定开放题fit，未借源卡要求外的前提补剧情。',
                                            original_body_edited=False),
                           query_body_review=dict(checks=pair, issues={k: reason for k in pair_issues},
                                                  question_quote=r['question'], question_sha256=r['question_sha256'],
                                                  body_sha256=r['body_raw_sha256'],
                                                  reading_material=r['full_proposed_question_record'].get('original_story_material'),
                                                  body_minor_not_automatically_question_fault=True, question_edited=False),
                           source_input_file=str(INPUT), source_input_file_sha256=EXPECTED,
                           source_input_row_canonical_sha256=dig(r), full_original_input=r,
                           raw_body_sha256=tsha(r['body_raw']), derived_body_sha256=r['derived_single_paragraph_sha256'],
                           body_review_pass=all(v is True for v in checks.values()), query_review_pass=all(pair.values()),
                           full_actual_question_rawbody_and_job_brief_read=True,
                           review_identity='AI non-author independent of body teacher and question/card author; not human/expert certification or blind evaluation',
                           grade_is_reading_target_not_actor_age=True, teacher_self_review_not_used=True,
                           source_raw_EOS_not_semantic_quality_pass=True, student_codec_gate=None,
                           new_parent_count=0, training_ready=False, deployment=False,
                           reviewed_at=datetime.now().astimezone().isoformat(timespec='seconds')))
    p = OUT / 'reviews.actual50.joint.jsonl'
    with p.open('x', encoding='utf8', newline='\n') as stream:
        for row in result:
            stream.write(canon(row) + '\n')
    write(OUT / 'input-binding.json', dict(input_file=str(INPUT), input_sha256=EXPECTED,
                                          source_files=source_hashes, held640_file_sha256=sha(heldpath),
                                          job_input_raw_card_question_parent_and_body_SHA_exact=True,
                                          original_paragraphs_preserved=True, source_EOS_not_student_stop=True,
                                          six_labels_and_held640_and_CR_zero=True, training_ready=False, deployment=False))
    summary = dict(finished_at=datetime.now().astimezone().isoformat(), original_fulltext_review_count=50,
                   decisions=dict(Counter(r['decision'] for r in result)), review_sha256=sha(p),
                   teacher_calls=0, new_parents=0, training_ready=False, deployment=False)
    write(OUT / 'summary.json', summary)
    print(canon(summary))


if __name__ == '__main__':
    main()
