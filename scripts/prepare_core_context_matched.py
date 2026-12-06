"""Freeze development controls for name transfer and independent context worlds."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import json
import random
import re

import validate_elementary_core_context as validator


ROOT = Path(__file__).resolve().parents[1]
SEED = 'elementary-core-context-matched-20261205-v2'
FAMILIES = ('location', 'tracking', 'state', 'copy')
VIEWS = {'location': ('direct', 'proof'), 'tracking': ('direct', 'proof'),
         'state': ('dialogue',), 'copy': ('dialogue',)}
AXES = ('family', 'sorted_actual_name_lengths', 'actual_subtype', 'fact_count_or_turn_count',
        'location_alternative_position', 'copy_fields_order_target_and_displayed_value_profiles',
        'chronological_identifier_profiles')


def literal_pattern(values):
    return re.compile('|'.join(map(re.escape, sorted(values, key=lambda value: (-len(value), value)))))


def rename_messages(messages, replacement):
    pattern = literal_pattern(replacement)
    return [{**message, 'content': pattern.sub(lambda match: replacement[match[0]], message['content'])}
            for message in messages]


def check_aliases(observed, replacement):
    names = set(observed['names'])
    aliases = set(replacement.values())
    if (not names or replacement.keys() != names or len(aliases) != len(names) or names & aliases
            or any(len(name) not in (3, 4) or len(alias) != len(name) for name, alias in replacement.items())):
        raise ValueError('replace every actual name with a distinct unseen name of the same length')
    for alias in aliases:
        validator.checked_name(alias)


def check_renamed_pair(original, modified, replacement):
    seen = validator.validate(original)
    check_aliases(seen, replacement)
    observed = validator.validate(modified)
    inverse = {alias: name for name, alias in replacement.items()}
    if (modified['messages'] != rename_messages(original['messages'], replacement)
            or rename_messages(modified['messages'], inverse) != original['messages']
            or set(observed['names']) != set(replacement.values())):
        raise ValueError('every user turn and assistant reference must preserve the same name substitution')
    if (shape(seen) != shape(observed) or seen['identifiers'] != observed['identifiers']
            or observed['answer'] != replacement.get(seen['answer'], seen['answer'])):
        raise ValueError('the rename changed the world structure, identifier or reference answer')
    return observed


def renamed_row(original, replacement):
    check_aliases(validator.validate(original), replacement)
    modified = {**original, 'messages': rename_messages(original['messages'], replacement)}
    observed = validator.validate(modified, check_bindings=False)
    modified.update(answer_spans=observed['answer_spans'], critical_spans=observed['critical_spans'],
                    metadata={**original['metadata'], 'entities': observed['names'],
                              'critical_values': observed['critical_values'], 'subtype': observed['category'],
                              'level': observed['level']})
    check_renamed_pair(original, modified, replacement)
    return modified


def value_profile(value):
    return (len(value), value.startswith('0'), any(character.isalpha() for character in value))


def shape(observed):
    copy = observed.get('copy_shape')
    copy_profile = () if copy is None else (
        copy['field_pair'], copy['target_field'], copy['display_first_field'],
        tuple(map(value_profile, copy['displayed_values'])),
    )
    return (observed['family'], tuple(sorted(map(len, observed['names']))), observed['category'],
            observed['level'], observed.get('alternative_position'), copy_profile,
            tuple(map(value_profile, observed['identifiers'])))


@dataclass
class World:
    parent: str
    observed: dict
    views: dict

    @property
    def shape(self):
        return shape(self.observed)

    @property
    def identity(self):
        return self.observed['world_key']


def load_worlds(path, split, entries):
    worlds = {}
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            observed = validator.validate(row)
            parent, mode = row['source_document_id'], row['format']
            world = worlds.setdefault(parent, World(parent, observed, {}))
            if (row['split'] != split or mode in world.views or shape(observed) != world.shape
                    or any(observed[key] != world.observed[key]
                           for key in ('world_key', 'fact_key', 'answer', 'names', 'identifiers'))):
                raise ValueError(f'invalid partition or inconsistent views for {parent}')
            world.views[mode] = row
    if len({world.identity for world in worlds.values()}) != len(worlds):
        raise ValueError('duplicate actual world in ' + split)
    if (sum(len(world.views) for world in worlds.values()) != entries
            or any(set(world.views) != set(VIEWS[world.shape[0]]) for world in worlds.values())):
        raise ValueError('missing rows or required paired views in ' + split)
    return list(worlds.values())


def exact_quota_pairs(left, right, seed):
    def cells(worlds):
        groups = defaultdict(list)
        for world in worlds:
            groups[world.shape].append(world)
        return groups

    left_cells, right_cells = cells(left), cells(right)
    rng = random.Random(seed)
    pairs = []
    for cell in sorted(left_cells.keys() & right_cells.keys(), key=repr):
        left_group = sorted(left_cells[cell], key=lambda world: world.parent)
        right_group = sorted(right_cells[cell], key=lambda world: world.parent)
        rng.shuffle(left_group)
        rng.shuffle(right_group)
        pairs.extend(zip(left_group, right_group))
    return pairs


def sample_independent_pairs(pairs, minimum):
    ordinary = defaultdict(list)
    copy_cells = defaultdict(lambda: ([], []))
    for pair in pairs:
        world = pair[0]
        family = world.shape[0]
        if family != 'copy':
            ordinary[family].append(pair)
            continue
        observed = world.observed
        copy = observed['copy_shape']
        cell = (observed['category'], copy['field_pair'], copy['display_first_field'], copy['turns'],
                tuple(map(value_profile, copy['displayed_values'])))
        copy_cells[cell][copy['target_position']].append(pair)
    blocks = defaultdict(list)
    for cell, (first_target, last_target) in copy_cells.items():
        blocks[cell[0]].extend(zip(first_target, last_target))

    rng = random.Random(f'{SEED}:independent-subsample')
    selected = [pair for family in FAMILIES[:-1]
                for pair in rng.sample(ordinary[family], min(minimum, len(ordinary[family])))]
    block_count = (minimum + 1) // 2
    fifth = block_count // 5
    quotas = {'name': fifth, 'mixed': fifth, 'result': fifth, 'numeric': block_count - 3 * fifth}
    for category, quota in quotas.items():
        for block in rng.sample(blocks[category], min(quota, len(blocks[category]))):
            selected.extend(block)
    return selected, {category: 2 * len(blocks[category]) for category in quotas}


def balanced_name_copy(group, minimum, rng):
    cells = {(display_first, target): [] for display_first in (0, 1) for target in (0, 1)}
    for world in group:
        copy = world.observed['copy_shape']
        cells[copy['display_first_field'], copy['target_position']].append(world)
    per_cell = min((minimum + 3) // 4, *(len(worlds) for worlds in cells.values()))
    if not per_cell:
        return []
    for _ in range(256):
        sample = [world for worlds in cells.values() for world in rng.sample(worlds, per_cell)]
        if copy_shortcut_gate(describe_copy(world.observed for world in sample), ('name',)):
            return sample
    return sample


def name_controls(worlds, reserved, minimum):
    eligible = defaultdict(list)
    for world in worlds:
        if world.parent not in reserved and world.shape[1]:
            eligible[world.shape[0]].append(world)
    selected, rng = [], random.Random(f'{SEED}:name-control-sample')
    for family in FAMILIES:
        group = sorted(eligible[family], key=lambda world: world.parent)
        sample = balanced_name_copy(group, minimum, rng) if family == 'copy' else rng.sample(group, min(minimum, len(group)))
        selected.extend(sample)
    return selected, {family: len(eligible[family]) for family in FAMILIES}


def names_visible_in_worlds(pool, worlds):
    first_letters = {name[0] for name in pool}
    hits = set()
    for world in worlds:
        for row in world.views.values():
            for message in row['messages']:
                content = message['content']
                for index, letter in enumerate(content):
                    if letter in first_letters:
                        hits.update({content[index:index + length] for length in (3, 4)} & pool)
    return hits


def case(row, panel, scope, source_sha256, pair_id):
    observed = validator.validate(row)
    mode = observed['mode']
    references = [message['content'] for message in row['messages'][1::2]]
    return {
        'id': f'{SEED}:{panel}:{scope}:{row["id"]}', 'panel': panel,
        'source_id': row['id'], 'scope': scope, 'family': row['category'], 'category': row['category'],
        'parent': row['source_document_id'], 'view': mode, 'source_sha256': source_sha256, 'pair_id': pair_id,
        'messages': row['messages'], 'expected': references[-1], 'assistant_references': references,
        'oracle_answer': observed['answer'], 'oracle_kind': 'reference', 'source_row': row,
        'actual_world_key': observed['world_key'], 'actual_fact_key': observed['fact_key'],
        'rolling': mode == 'dialogue', 'maximum': 96 if mode == 'direct' else 256,
    }


def describe_copy(observations):
    hits, counts = defaultdict(Counter), Counter()
    field_and_target = defaultdict(Counter)
    for observed in observations:
        copy = observed.get('copy_shape')
        if copy is None:
            continue
        group = 'name' if observed['category'] == 'name' else 'non_name'
        first, second = copy['displayed_values']
        guesses = {'first': 0, 'last': 1, 'primary_field': copy['display_first_field'],
                   'shorter_then_first': int(len(first) > len(second)),
                   'longer_then_first': int(len(first) < len(second))}
        if group == 'non_name':
            guesses['leading_zero_then_first'] = int(not first.startswith('0') and second.startswith('0'))
        counts[group] += 1
        field_and_target[group][f'{copy["display_first_field"]}:{copy["target_position"]}'] += 1
        for name, guess in guesses.items():
            hits[group][name] += guess == copy['target_position']
    return {group: {'worlds': count, 'correct': dict(hits[group]), 'display_first_field_by_target_position': dict(field_and_target[group]),
                    'accuracy': {name: score / count for name, score in hits[group].items()}}
            for group, count in counts.items()}


def copy_shortcut_gate(report, required_groups):
    return all(group in report and max(report[group]['correct'].values()) * 2 <= report[group]['worlds']
               for group in required_groups)


def split_metrics(worlds):
    return {family: {
        'worlds': sum(world.shape[0] == family for world in worlds),
        'name_profile': dict(Counter('/'.join(map(str, world.shape[1])) or 'no-names'
                                     for world in worlds if world.shape[0] == family)),
        'subtype': dict(Counter(world.observed['category'] for world in worlds if world.shape[0] == family)),
    } for family in FAMILIES}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def record_file(path, expected=None):
    digest = validator.file_digest(path)
    if expected is not None and expected != digest:
        raise ValueError(f'frozen SHA256 mismatch for {path}')
    return digest


def prepare(source, out, minimum):
    if out.exists():
        raise FileExistsError(f'output already exists: {out}')
    if minimum <= 0:
        raise ValueError('minimum worlds per family must be positive')
    manifest_path = source / 'manifest.json'
    frozen = read_json(manifest_path)
    pool_file = source / frozen['name_pool']['path']
    history_file = source / frozen['historical_name_exclusion']['path']
    vocabulary_file = ROOT / frozen['frozen_vocabulary_coverage']['path']
    validator_file = Path(validator.__file__).resolve()
    compatibility_files = {path: digest for path, digest in frozen['source_code_sha256'].items()
                           if Path(path).name in (validator_file.name, 'course_row_contract.py')}
    sources = {manifest_path: None, pool_file: frozen['name_pool']['sha256'],
               history_file: frozen['historical_name_exclusion']['sha256'],
               vocabulary_file: frozen['frozen_vocabulary_coverage']['sha256'],
               Path(__file__).resolve(): None,
               **{ROOT / path: digest for path, digest in compatibility_files.items()}}
    for split in ('train', 'dev'):
        sources[source / f'{split}.jsonl'] = frozen['files'][f'{split}.jsonl']['sha256']
    before = {path: record_file(path, expected) for path, expected in sources.items()}
    pool_text = pool_file.read_text(encoding='utf-8')
    dev_entry = re.search(r'(?m)^  "dev":\s*', pool_text)
    if dev_entry is None:
        raise ValueError('frozen name pool has no development array')
    dev_pool = set(json.JSONDecoder().raw_decode(pool_text, dev_entry.end())[0])
    if len(dev_pool) != frozen['name_pool']['available_names_per_partition']['dev']:
        raise ValueError('development name pool size differs from its frozen declaration')
    exclusion = read_json(history_file)
    dev_history = exclusion['candidates']['dev']
    if (exclusion['selected_name_pool']['sha256'] != before[pool_file]
            or dev_history['frozen_pool_names'] != len(dev_pool)
            or dev_history['frozen_names_seen_in_scanned_sources'] != 0):
        raise ValueError('development name pool lacks the frozen historical exclusion evidence')
    train, dev = (load_worlds(source / f'{split}.jsonl', split, frozen['files'][f'{split}.jsonl']['rows'])
                  for split in ('train', 'dev'))
    all_train_world_keys = {world.identity for world in train}
    all_dev_world_keys = {world.identity for world in dev}
    if all_train_world_keys & all_dev_world_keys:
        raise ValueError('actual development world overlaps training')
    actual_dev_names = {name for world in dev for name in world.observed['names']}
    if not actual_dev_names <= dev_pool:
        raise ValueError('actual development names are outside the frozen development pool')
    train_name_hits = names_visible_in_worlds(dev_pool, train)
    if train_name_hits & actual_dev_names:
        raise ValueError('actual development full name appears in the training messages')
    vocabulary = set(read_json(vocabulary_file))
    available_names = dev_pool - train_name_hits - actual_dev_names
    name_pool = {length: sorted(name for name in available_names if len(name) == length and set(name) <= vocabulary)
                 for length in (3, 4)}

    common_train = [world for world in train if set(world.shape[1]) <= {3, 4}]
    common_dev = [world for world in dev if set(world.shape[1]) <= {3, 4}]
    capacity_pairs = exact_quota_pairs(common_train, common_dev, f'{SEED}:independent-pairs')
    pairs, copy_chance_capacity = sample_independent_pairs(capacity_pairs, minimum)
    selected_train = [left for left, right in pairs]
    selected_dev = [right for left, right in pairs]
    if any(len({world.parent for world in sample}) != len(sample) for sample in (selected_train, selected_dev)):
        raise ValueError('independent matching reused a world')
    left = Counter(world.shape for world in selected_train)
    right = Counter(world.shape for world in selected_dev)
    if left != right:
        raise ValueError('independent matching failed exact joint structural quotas')
    selected_names, name_capacity = name_controls(common_train, {world.parent for world in selected_train}, minimum)

    queues = {'same-world-name': [], 'independent-world': []}
    source_hash = {split: before[source / f'{split}.jsonl'] for split in ('train', 'dev')}
    reserved_keys = all_train_world_keys | all_dev_world_keys
    aliases_used, renamed_keys, renamed_observations = set(), set(), []
    rng = random.Random(f'{SEED}:aliases')
    for world in selected_names:
        names = world.observed['names']
        replacement = {}
        for length in (3, 4):
            originals = sorted(name for name in names if len(name) == length)
            replacement.update(zip(originals, rng.sample(name_pool[length], len(originals))))
        aliases_used.update(replacement.values())
        pair_id = f'name:{world.parent}'
        identity = None
        for view in VIEWS[world.shape[0]]:
            original = world.views[view]
            modified = renamed_row(original, replacement)
            observation = validator.validate(modified)
            keys = (observation['world_key'], observation['fact_key'])
            if identity is not None and keys != identity:
                raise ValueError('renamed direct and proof views disagree on the actual world or fact')
            identity = keys
            queues['same-world-name'].extend((
                case(original, 'same_world_name', 'trained_world_original_names', source_hash['train'], pair_id),
                case(modified, 'same_world_name', 'trained_world_unseen_names', source_hash['train'], pair_id),
            ))
        if observation['world_key'] in reserved_keys or observation['world_key'] in renamed_keys:
            raise ValueError('renamed actual world collides with another world')
        renamed_keys.add(observation['world_key'])
        renamed_observations.append(observation)

    for trained, held in pairs:
        pair_id = f'world:{trained.parent}:{held.parent}'
        for view in VIEWS[trained.shape[0]]:
            queues['independent-world'].extend((
                case(trained.views[view], 'independent_world', 'trained_world_structure_control',
                     source_hash['train'], pair_id),
                case(held.views[view], 'independent_world', 'development_independent_world',
                     source_hash['dev'], pair_id),
            ))

    all_ids = [entry['id'] for rows in queues.values() for entry in rows]
    if len(all_ids) != len(set(all_ids)):
        raise ValueError('duplicate case identity')
    after = {path: record_file(path, before[path]) for path in sources}
    original_metrics, trained_metrics, dev_metrics = map(split_metrics, (selected_names, selected_train, selected_dev))
    name_shortcuts = {'trained_world_original_names': describe_copy(world.observed for world in selected_names),
                      'trained_world_unseen_names': describe_copy(renamed_observations)}
    independent_shortcuts = {'trained_world_structure_control': describe_copy(world.observed for world in selected_train),
                             'development_independent_world': describe_copy(world.observed for world in selected_dev)}
    names_gate = all(copy_shortcut_gate(metrics, ('name',)) for metrics in name_shortcuts.values())
    independent_gate = all(copy_shortcut_gate(metrics, ('name', 'non_name')) for metrics in independent_shortcuts.values())
    met = all(metrics[family]['worlds'] >= minimum
              for metrics in (original_metrics, trained_metrics, dev_metrics) for family in FAMILIES) and names_gate and independent_gate
    capacity = Counter(left.shape[0] for left, _ in capacity_pairs)
    report = {
        'schema': SEED, 'seed': SEED, 'development_only': True, 'training_ready': False, 'deployment': False,
        'minimum_worlds_per_family_per_scope': minimum, 'matched_target_met': met,
        'source_files': {path.as_posix(): {'sha256_before': before[path], 'sha256_after': after[path]}
                         for path in sources},
        'sealed_cases_opened': False,
        'consumption': {'model_messages': 'user turns from messages only; rolling assistant history is generated',
                        'offline_only': ['expected', 'assistant_references', 'oracle_answer', 'source_row'],
                        'maximum_new_tokens': {'direct': 96, 'proof': 256, 'dialogue': 256}},
        'name_exclusion': {'historical_sources_in_frozen_exclusion': len(exclusion['sources']),
                           'historical_active_manifest': exclusion['active_manifest'],
                           'actual_development_names': len(actual_dev_names),
                           'actual_train_rows_scanned_for_full_name_substrings': frozen['files']['train.jsonl']['rows'],
                           'development_and_alias_full_name_occurrences_in_context_train': 0,
                           'alias_names_used': len(aliases_used), 'alias_names_by_length': dict(Counter(map(len, aliases_used))),
                           'alias_pool_by_length': {length: len(names) for length, names in name_pool.items()},
                           'alias_name_overlap_with_actual_development_names': len(aliases_used & actual_dev_names)},
        'original_unmatched_development_structure_tv': frozen['partitions']['dev']['structure_tv_vs_train'],
        'same_world_name': {'unique_world_pairs': len(selected_names), 'matched_on': 'exact name-length bijection',
                            'eligible_after_reserving_independent_train_worlds': name_capacity,
                            'both_scopes': original_metrics,
                            'scope_limits': 'Same original worlds and content. Only actual names of length 3–4 are changed.',
                            'no_query_copy_heuristics': name_shortcuts, 'copy_shortcut_gate_at_most_half': names_gate},
        'independent_world': {'unique_pairs': len(pairs), 'axes': AXES,
                              'eligible_training': split_metrics(common_train),
                              'eligible_development': split_metrics(common_dev),
                              'trained_world_structure_control': trained_metrics,
                              'development_independent_world': dev_metrics,
                              'exact_joint_capacity_by_family': dict(capacity),
                              'exact_joint_capacity_not_selected_by_family': {
                                  family: capacity[family] - dev_metrics[family]['worlds'] for family in FAMILIES},
                              'copy_balanced_target_capacity_by_category': copy_chance_capacity,
                              'joint_structure_tv': validator.total_variation(left, right),
                              'joint_integer_quotas': [{'axes': cell, 'worlds_per_scope': count}
                                                       for cell, count in sorted(left.items(), key=lambda entry: repr(entry[0]))],
                              'scope_limits': 'Actual disjoint worlds under shared templates and source formats in the common 3–4 character domain.',
                              'no_query_copy_heuristics': independent_shortcuts,
                              'copy_shortcut_gate_at_most_half': independent_gate},
        'exclusions': ['length-2 names', 'unmatched joint cells', 'sealed worlds',
                       'nameless and identifier-only worlds in the same-world name control'],
        'training_world_overlap_between_panels': len({world.parent for world in selected_train}
                                                    & {world.parent for world in selected_names}),
    }
    out.mkdir(parents=True, exist_ok=False)
    report['files'] = {}
    for panel, rows in queues.items():
        panel_dir = out / panel
        panel_dir.mkdir()
        target = panel_dir / 'cases.jsonl'
        with target.open('x', encoding='utf-8', newline='\n') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n')
        panel_manifest = {
            'cases_sha256': record_file(target), 'rows': len(rows), 'development_only': True,
            'limitations': [report[panel.replace('-', '_')]['scope_limits'],
                            'Literal reference agreement is a lower bound; check semantic and rolling correctness separately.'],
        }
        sidecar = panel_dir / 'manifest.json'
        with sidecar.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(panel_manifest, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
        report['files'][f'{panel}/cases.jsonl'] = {'rows': len(rows), 'sha256': panel_manifest['cases_sha256']}
        report['files'][f'{panel}/manifest.json'] = {'sha256': record_file(sidecar)}
    with (out / 'manifest.json').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'data/elementary-core-coverage-v2/context')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--minimum', type=int, default=100)
    args = parser.parse_args()
    report = prepare(args.source.resolve(), args.out.resolve(), args.minimum)
    print(json.dumps({'matched_target_met': report['matched_target_met'], 'files': report['files'],
                      'name_control_pairs': report['same_world_name']['unique_world_pairs'],
                      'independent_pairs': report['independent_world']['unique_pairs'],
                      'joint_structure_tv': report['independent_world']['joint_structure_tv']}, ensure_ascii=False))
    return 0 if report['matched_target_met'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
