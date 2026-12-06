"""LOCAL ONLY exact originals, ordered from frozen pending list; no upload jobs."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/balanced-writing-v1'
PENDING = BASE / 'legacy1939-local-review-index-v1/remaining1723.exact-original-review-pending.local-only.jsonl'
INDEX = PENDING.parent / 'all1939.index.local-only.jsonl'


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def prepare(start, output):
    assert sha(PENDING.read_bytes()) == '8b7f93ab3d992e5d9f07e39042557d00b1e900097df37093af63b5bf30ab42e8'
    assert sha(INDEX.read_bytes()) == 'f4f7c95ec4ae56bd8349f9521cc5ddb064436d4b5bb0f6e5969fb969cef9da8c'
    pending = rows(PENDING)
    selected = pending[start:start + 20]
    assert len(selected) == 20
    ledger_path = ROOT / selected[0]['old1939_ledger']
    assert sha(ledger_path.read_bytes()) == selected[0]['old1939_ledger_sha256']
    ledger = rows(ledger_path)
    primary_path = Path(selected[0]['bnu_primary_local_only'])
    assert sha(primary_path.read_bytes()) == selected[0]['bnu_primary_sha256']
    primary = rows(primary_path)
    batch = []
    for position, item in enumerate(selected, 1):
        old = ledger[item['old1939_ledger_line'] - 1]
        assert old['document_id'] == item['legacy_id']
        body = old['original_body']
        assert sha(body) == item['original_body_sha256']
        match = item['bnu_matching_raw_sources'][0]
        raw = primary[match['raw_index_zero_based']]
        assert raw['grade'] == item['source_grade']
        assert sha(raw['title']) == match['raw_title_sha256']
        batch.append(dict(batch_position=position, legacy_id=item['legacy_id'], source_grade=item['source_grade'],
                          grade_verified_from_source=item['grade_verified_from_source'], source_title_local_only=raw['title'],
                          source_body=body, source_body_sha256=sha(body), index_source=str(INDEX.relative_to(ROOT)),
                          index_source_sha256=sha(INDEX.read_bytes()), index_line_one_based=item['old1939_ordinal_zero_based'] + 1,
                          selection_pending_file_sha256=sha(PENDING.read_bytes()), selection_position_in_pending=start + position,
                          source_provenance=item, local_only=True, not_for_gpu_or_external_upload=True,
                          training_ready=False, deployment=False, new_parent_count=0))
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    target = output / 'inputs.original20.local-only.jsonl'
    with target.open('x', encoding='utf-8', newline='\n') as stream:
        for item in batch:
            stream.write(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n')
    print(json.dumps(dict(rows=20, path=str(target.relative_to(ROOT)), sha256=sha(target.read_bytes()), ids=[r['legacy_id'] for r in batch], machine_inventory_not_semantic_review=True), ensure_ascii=False))


if __name__ == '__main__':
    prepare(int(sys.argv[1]), sys.argv[2])
