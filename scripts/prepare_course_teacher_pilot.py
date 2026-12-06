"""Freeze a small, stratified teacher pilot; never rewrite an existing directory."""
import hashlib
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    out = root / 'out/balanced-course-training-20261203/teacher-pilot-v1'
    out.mkdir(exist_ok=False)
    sources = {
        'writing': root/'data/balanced-writing-v1/plan/jobs.pilot.jsonl',
        'dialogue': root/'data/legacy-reviewed-course-v1/dialogue-plan/generation.pilot.jobs.jsonl',
        'legacy': root/'data/legacy-reviewed-course-v1/base-review/review.pilot.jobs.jsonl',
    }
    all_jobs = []
    manifest = {'teacher_only': True, 'student_training_performed': False, 'sources': {}}
    for kind, source in sources.items():
        rows = [json.loads(s) for s in source.read_text(encoding='utf-8-sig').splitlines() if s]
        if kind == 'dialogue':
            selected = {}
            # One concrete dialogue per topic, rotating through multi-turn lengths.
            topics = sorted({r['metadata']['plan']['topic'] for r in rows})
            for i, topic in enumerate(topics):
                candidates = [r for r in rows if r['metadata']['plan']['topic'] == topic]
                target = 2 + i % 5
                selected[topic] = min(candidates, key=lambda r: (abs(r['metadata']['plan']['turns']-target), r['id']))
            rows = list(selected.values())
        dest = out/(kind+'.jobs.jsonl')
        dest.write_text(''.join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':'))+'\n' for r in rows), encoding='utf-8')
        manifest['sources'][kind] = {'path': str(source.relative_to(root)), 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'selected_rows': len(rows), 'jobs_sha256': hashlib.sha256(dest.read_bytes()).hexdigest()}
        all_jobs.extend(rows)
    assert len({r['id'] for r in all_jobs}) == len(all_jobs)
    (out/'all.jobs.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':'))+'\n' for r in all_jobs), encoding='utf-8')
    manifest['jobs'] = len(all_jobs)
    (out/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == '__main__':
    main()
