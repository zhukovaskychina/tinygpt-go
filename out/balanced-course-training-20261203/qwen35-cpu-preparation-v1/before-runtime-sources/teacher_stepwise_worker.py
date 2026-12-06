"""Offline data generation from frozen user trajectories and real rolling replies.

Only system/users and previously generated replies enter the teacher prompt.
Expected constraints, gold answers and scene metadata NEVER enter that prompt.
This is a data-authoring worker, not a student runtime agent or solver.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import time
import traceback

from prompt_contract import assert_no_task_markers, TASK_LABELS
from teacher_course_worker import teacher_generation_contract


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def visible_input(row, history):
    """Deliberately whitelist prompt fields; metadata is not an instruction."""
    if not history or len(history)%2!=1:
        raise ValueError('visible history must end with current user')
    for i,message in enumerate(history):
        if message['role'] != ('user' if i%2==0 else 'assistant'):
            raise ValueError('invalid visible role order')
    result = [{'role':'system','content':row['system']}, *[dict(m) for m in history]]
    assert_no_task_markers(result)
    return result


def unpack_reply(values, eos_ids, tokenizer):
    end = next((n for n,v in enumerate(values) if v in eos_ids), None)
    actual = values[:end] if end is not None else values
    return tokenizer.decode(actual, skip_special_tokens=True), actual, 'eos' if end is not None else 'length'


def main(args=None, engine=None, service_context=None):
    if args is None:
        ap = argparse.ArgumentParser(description=__doc__)
        ap.add_argument('--model', type=Path, required=True)
        ap.add_argument('--trajectories', type=Path, required=True)
        ap.add_argument('--out', type=Path, required=True)
        ap.add_argument('--batch', type=int, default=24)
        ap.add_argument('--seed', type=int, default=20261203)
        args = ap.parse_args()
    if getattr(args,'enable_thinking',False) is not False:
        raise ValueError('stepwise enable_thinking must remain strictly False; thoughts cannot enter public history')
    if args.batch < 1:
        raise ValueError('batch must be positive')
    args.out.mkdir(parents=True, exist_ok=False)
    started = now()
    clock = time.monotonic()
    meta = {'started_at': started, 'status': 'starting', 'teacher_only': True,
            'student_training_performed': False, 'worker_sha256': sha(__file__),
            'normalizer_sha256': sha(Path(__file__).with_name('prompt_contract.py')),
            'seed': args.seed, 'batch': args.batch, 'repetition_penalty': 1.05,
            'model_reused': engine is not None,
            'rng_policy': 'torch.manual_seed reset after model acquisition for each request',
            'requested_enable_thinking': False}
    if service_context is not None:
        meta['service'] = dict(service_context)
    mp = args.out/'run.meta.json'
    def save_meta():
        mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    save_meta()
    print('teacher_stepwise_started_at='+started, flush=True)
    completed = total_tokens = 0
    histories = {}
    responses = {}
    blocked = {}
    try:
        source = [json.loads(x) for x in args.trajectories.read_text(encoding='utf-8-sig').splitlines() if x]
        if not source or len({r['id'] for r in source}) != len(source):
            raise ValueError('empty or duplicate trajectory IDs')
        for row in source:
            if not isinstance(row['users'], list) or not row['users'] or not all(isinstance(x, str) and x.strip() for x in row['users']):
                raise ValueError('users must be nonempty natural strings')
            assert_no_task_markers([{'content': row['system']}, *[{'content': x} for x in row['users']]])
            histories[row['id']] = []
            responses[row['id']] = []
        verified = args.model.parent/'verified-model.json'
        vm = json.loads(verified.read_text(encoding='utf-8'))
        if Path(vm['local_model_path']).resolve() != args.model.resolve():
            raise ValueError('verified teacher path mismatch')
        meta.update(trajectories_sha256=sha(args.trajectories), model_manifest_sha256=sha(verified),
                    model=str(args.model.resolve()), trajectory_count=len(source),
                    requested_assistant_turns=sum(len(r['users']) for r in source))
        save_meta()
        if engine is None:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            tok = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False, padding_side='left')
            if tok.pad_token_id is None:
                tok.pad_token = tok.eos_token
            model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16,
                        attn_implementation='sdpa', local_files_only=True, trust_remote_code=False).to('cuda').eval()
        else:
            torch, tok, model = engine.torch, engine.tokenizer, engine.model
        torch.manual_seed(args.seed)
        contract = teacher_generation_contract(model)
        meta['teacher_generation_contract'] = contract
        last_logits = contract['last_logits_argument']
        eos = model.generation_config.eos_token_id
        eos_ids = set(eos if isinstance(eos, list) else [eos]) | {tok.eos_token_id}
        meta['status'] = 'running'
        save_meta()
        print(f'teacher_stepwise_model_ready reused={engine is not None} elapsed={time.monotonic()-clock:.1f}s', flush=True)
        def stop_requested():
            return engine is not None and engine.stop_requested
        with (args.out/'turns.raw.jsonl').open('x', encoding='utf-8', buffering=1) as stream:
            for turn in range(max(len(r['users']) for r in source)):
                if stop_requested():
                    break
                groups = {}
                for row in source:
                    if row['id'] not in blocked and turn < len(row['users']):
                        histories[row['id']].append({'role': 'user', 'content': row['users'][turn]})
                        groups.setdefault((int(row.get('max_new_tokens',160)), float(row.get('temperature',.5))), []).append(row)
                for (limit, temperature), group in groups.items():
                    group.sort(key=lambda r: len(canonical(histories[r['id']])))
                    pos = 0
                    batch_size = args.batch
                    while pos < len(group) and not stop_requested():
                        batch = group[pos:pos+batch_size]
                        inputs = [visible_input(r, histories[r['id']]) for r in batch]
                        for messages in inputs:
                            assert_no_task_markers(messages)
                        prompts = [tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True, **contract['chat_template_kwargs']) for m in inputs]
                        tensors = tok(prompts, padding=True, return_tensors='pt').to('cuda')
                        width = tensors.input_ids.shape[1]
                        options = dict(max_new_tokens=limit, do_sample=temperature>0, pad_token_id=tok.pad_token_id,
                                       use_cache=True, repetition_penalty=1.05)
                        if temperature > 0:
                            options.update(temperature=temperature, top_p=.9)
                        if last_logits:
                            options[last_logits] = 1
                        try:
                            with torch.inference_mode():
                                sequences = model.generate(**tensors, **options)
                        except torch.cuda.OutOfMemoryError:
                            del tensors
                            torch.cuda.empty_cache()
                            if batch_size == 1:
                                raise
                            batch_size = max(1, batch_size//2)
                            print(f'teacher_stepwise_oom_retry batch={batch_size}', flush=True)
                            continue
                        for i, row in enumerate(batch):
                            values = sequences[i,width:].tolist()
                            reply, actual, reason = unpack_reply(values, eos_ids, tok)
                            record = {'trajectory_id':row['id'], 'trajectory_sha256':digest(row), 'turn':turn+1,
                                      'input_messages':inputs[i], 'input_sha256':digest(inputs[i]),
                                      'prompt_tokens':int(tensors.attention_mask[i].sum()), 'completion_tokens':len(actual),
                                      'raw_text':reply, 'finish_reason':reason, 'generated_at':now()}
                            stream.write(canonical(record)+'\n')
                            responses[row['id']].append(record)
                            histories[row['id']].append({'role':'assistant','content':reply})
                            if not reply.strip() or reason != 'eos' or any(marker in reply for marker in TASK_LABELS):
                                blocked[row['id']] = 'empty/length/task-marker output; never fed into later history'
                            completed += 1
                            total_tokens += len(actual)
                        stream.flush()
                        pos += len(batch)
                        del tensors, sequences
                        print(f'teacher_stepwise_turns={completed}/{meta["requested_assistant_turns"]} tokens={total_tokens} elapsed={time.monotonic()-clock:.1f}s', flush=True)
        with (args.out/'dialogues.candidate.jsonl').open('x', encoding='utf-8') as stream:
            for row in source:
                stream.write(canonical({'id':row['id'], 'source_trajectory':row, 'trajectory_sha256':digest(row),
                           'messages':histories[row['id']], 'actual_turns':len(responses[row['id']]),
                           'raw_output_sha256':digest(responses[row['id']]), 'blocked':blocked.get(row['id']),
                           'complete_trajectory':len(responses[row['id']])==len(row['users']) and row['id'] not in blocked,
                           'training_ready':False, 'semantic_review_pending':True})+'\n')
        meta.update(status='stopped' if stop_requested() else 'complete', finished_at=now(), completed_assistant_turns=completed,
                    generated_tokens=total_tokens, blocked_trajectories=blocked)
    except BaseException:
        meta.update(status='failed', stopped_at=now(), completed_assistant_turns=completed, error=traceback.format_exc())
        raise
    finally:
        save_meta()
        print('finished_at='+meta.get('finished_at',meta.get('stopped_at',now())), flush=True)


if __name__ == '__main__':
    main()
