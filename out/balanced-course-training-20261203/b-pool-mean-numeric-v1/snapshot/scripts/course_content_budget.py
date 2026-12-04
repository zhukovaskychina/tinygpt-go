"""CPU-only budget accounting for this repository's learned-position Go GPT.

Counts Unicode content characters, which equal direct character-token positions
before speaker/persona/boundary encoding. This is not a generic transformer or
teacher-model parameter estimator, nor a semantic/near-duplicate verifier.
"""
from collections import Counter
import hashlib
import json

from prompt_contract import normalize_training_messages


def student_budget(config, actual_parameters=None):
    fields = ('dim', 'layers', 'heads', 'vocab_size', 'context')
    if any(type(config.get(k)) is not int or config[k] <= 0 for k in fields):
        raise ValueError('student budget requires the Go GPT configuration, not a teacher architecture')
    if config.get('alibi', False) or config['dim'] % config['heads']:
        raise ValueError('student budget supports learned-position Go GPT with divisible heads only')
    d, l, v, c = (config[k] for k in ('dim', 'layers', 'vocab_size', 'context'))
    count = 12*l*d*d + 4*l*d + 2*d + 2*v*d + c*d
    if actual_parameters is not None and (type(actual_parameters) is not int or actual_parameters != count):
        raise ValueError('actual student parameter count differs from Go GPT layout')
    return dict(actual_student_parameters=count, minimum_semantic_content_characters=max(40_000_000, 2*count),
                parameter_formula='12*L*D^2+4*L*D+2*D+2*V*D+C*D',
                architecture_scope='Go GPT learned positions, separate token/head, bias-free linear layers, trainable LayerNorm scale/bias',
                student_config={k:config[k] for k in fields}, gelu=bool(config.get('gelu', False)))


def semantic_messages(row):
    messages = row['messages']
    if 'wire_messages' in row:
        from build_planning_tools import adapt_wire
        wire = normalize_training_messages(row['wire_messages'])
        adapted, _ = adapt_wire(wire)
        if normalize_training_messages(adapted) != messages:
            raise ValueError('wire metadata does not reproduce actual model messages')
        return [m for m in wire if m['role'] in ('user', 'assistant')]
    # Missing wire must not cause schema/result carriers to count as prose.
    for m in messages:
        try: value = json.loads(m['content'])
        except (ValueError, TypeError): continue
        if isinstance(value, dict) and (set(value) == {'schema_context', 'user_message'} or
                                       set(value) == {'tool_result', 'tool_call_id', 'name'}):
            raise ValueError('tool carrier requires lossless wire messages for semantic budget')
    return messages


class ContentAudit:
    def __init__(self):
        self.raw = self.semantic = self.occurrences = self.unique_characters = 0
        self.text_hashes = set(); self.row_hashes = set(); self.unique_row_characters = 0
        self.documents = Counter(); self.document_max = {}; self.facts = Counter()
        self.document_content = Counter(); self.document_supervised = Counter()
        self.fact_content = Counter(); self.fact_supervised = Counter()

    def add(self, row):
        actual = semantic_messages(row)
        raw = sum(len(m['content']) for m in row['messages'])
        count = sum(len(m['content']) for m in actual)
        self.raw += raw; self.semantic += count; self.occurrences += len(actual)
        origin = str(row.get('source_document_id') or row.get('original_work_id') or row.get('id'))
        self.documents[origin] += 1
        fact = str(row.get('fact_id') or row.get('fact_scene') or row.get('id'))
        self.facts[fact] += 1
        supervised = sum(len(m['content']) for m in actual if m['role']=='assistant')
        self.document_content[origin] += count; self.document_supervised[origin] += supervised
        self.fact_content[fact] += count; self.fact_supervised[fact] += supervised
        self.document_max[origin] = max(self.document_max.get(origin, 0), count)
        signature = hashlib.sha256(json.dumps([(m['role'],m['content']) for m in actual],
                                  ensure_ascii=False, separators=(',',':')).encode()).digest()
        if signature not in self.row_hashes:
            self.row_hashes.add(signature); self.unique_row_characters += count
        for m in actual:
            digest = hashlib.sha256(m['content'].encode('utf-8')).digest()
            if digest not in self.text_hashes:
                self.text_hashes.add(digest); self.unique_characters += len(m['content'])
        return dict(content_characters=raw, semantic_content_characters=count)

    def ledger(self):
        def items(rows, content, supervised):
            return {k:dict(task_rows=n, semantic_input_characters=content[k],
                           assistant_supervised_content_characters=supervised[k]) for k,n in rows.items()}
        return dict(documents=items(self.documents,self.document_content,self.document_supervised),
                    facts=items(self.facts,self.fact_content,self.fact_supervised),
                    note='Selected-input reuse before 1..2 epoch exposure; excludes schema/results and newline/EOS supervision. Runtime exposure ledger is separate.')

    def report(self):
        document_total = sum(self.document_max.values())
        return dict(content_characters=self.raw, semantic_content_characters=self.semantic,
                    unique_semantic_text_characters=self.unique_characters,
                    document_max_row_semantic_characters=document_total,
                    unique_semantic_rows=len(self.row_hashes),
                    gate_semantic_content_characters=self.unique_row_characters,
                    unique_semantic_texts=len(self.text_hashes), semantic_message_occurrences=self.occurrences,
                    repeated_semantic_text_occurrences=self.occurrences-len(self.text_hashes),
                    repeated_semantic_characters=self.semantic-self.unique_characters,
                    original_documents=len(self.documents), repeated_document_rows=sum(n-1 for n in self.documents.values()),
                    max_tasks_per_document=max(self.documents.values(), default=0),
                    original_facts=len(self.facts), repeated_fact_rows=sum(n-1 for n in self.facts.values()),
                    gate_count_policy='sum of content characters in deduplicated COMPLETE semantic (role,content) training rows; excludes metadata/schema/tool results/transport/persona/boundaries; message/document dedup counts are diagnostics only',
                    dedup_limits='Exact messages and declared document mappings only; not proof that all near-duplicate facts or repeated substrings across documents were detected.')
