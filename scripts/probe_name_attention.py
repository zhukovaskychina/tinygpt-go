#!/usr/bin/env python3
"""Inspect existing attention heads during teacher-forced name prediction on frozen training rows."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from itertools import groupby
import json
from pathlib import Path
import sys

import numpy as np
import torch

import name_attention_objective as objective
from train_binding_course import sha


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_SHA = "74f8cb907b0b04916fa3c60b233aeeaaada766864d7e5b207bfa993e978c6c08"
KINDS = {"copy", "ordinal", "left", "right", "larger", "smaller"}


def samples(directory, limit):
    registry = directory / "selection.json"
    path = directory / "train-binding.jsonl"
    if sha(registry) != REGISTRY_SHA:
        raise ValueError("expected the preregistered mixed-training-fit selection")
    lock = json.loads(registry.read_bytes())["stages"]["binding"]
    if sha(path) != lock["sha256"]:
        raise ValueError("frozen binding rows changed")
    rows, scenes = [], set()
    with path.open(encoding="utf8") as f:
        for scene, it in groupby(map(json.loads, f), key=lambda r: r["scene"]):
            group = list(it)
            if (scene in scenes or len(group) != 6 or {r["kind"] for r in group} != KINDS or
                    any(r["task"] != "binding" or r["split"] != "train" or r["group"] != scene or
                        r["id"] != scene + "-" + r["kind"] for r in group)):
                raise ValueError(f"invalid frozen scene {scene}")
            scenes.add(scene)
            if not limit or len(scenes) <= limit:
                rows.extend(group)
    if len(scenes) != lock["scenes"] or 6 * len(scenes) != lock["rows"]:
        raise ValueError("incomplete frozen selection")
    return rows


def geometry(row, enc, prefix, encode_row):
    ids, mask = encode_row(row, enc, prefix)
    first, width, keys, starts = objective.alignment(row, enc, prefix, ids, mask)
    q, name = row["question"], row["answer"]
    q0 = 1 + len(enc.encode(prefix + "问："))
    q1 = q0 + len(q)
    if enc.decode(ids[:first+1]) != prefix + "问：" + q + "\n答：答案：":
        raise ValueError("teacher-forced answer prefix differs from training")
    whole = sorted(p + j for p in starts for j in range(width))
    literal = [i for i in range(len(q)) if q.startswith(name, i)]
    result = []
    for j in range(width):
        query = first + j
        gold = [p + j for p in starts]
        token = ids[query + 1]
        if (enc.decode([token]) != name[j] or any(ids[p] != token for p in gold) or
                not all(q0 <= pos < q1 <= query for pos in keys)):
            raise ValueError("source or target offset mismatch")
        same_char = [p for p in keys if p not in gold and ids[p] == token]
        result.append(dict(id=row["id"], scene=row["scene"], kind=row["kind"], profile=row["profile"],
            question=q, answer=name, char_offset=j, gold_id=token, query_position=query,
            question_start=q0, question_end_exclusive=q1, answer_start=first+1, source_keys=list(keys),
            whole_gold_starts=list(starts), whole_gold_keys=whole, target_keys=gold,
            same_char_wrong_source_keys=same_char, literal_occurrences_in_question=len(literal)))
    return ids[:first+width], result


def head_readout(q, k, mask, batch_idx, query_idx, entity, gold, scale):
    """q,k are [B,T,H,D]. Mask is the same additive mask passed to the ordinary block."""
    b,t,h,_ = k.shape
    prior = mask.expand(b,h,t,t)[batch_idx, :, query_idx, :]
    if not torch.equal(torch.isfinite(prior), (torch.arange(t, device=k.device)[None, None] <=
                       query_idx[:,None,None]).expand_as(prior)):
        raise ValueError("unsupported attention domain: expected a full causal prefix")
    scores = torch.einsum("nhd,nthd->nht",q[batch_idx,query_idx].float(),k[batch_idx].float()) * scale + prior
    entity_scores = scores.masked_fill(~entity[:,None], float("-inf"))
    full_p, entity_p = scores.softmax(-1), entity_scores.softmax(-1)
    gold_h = gold[:,None]
    return {"full_mass":(full_p * gold_h).sum(-1), "entity_mass":(entity_p * gold_h).sum(-1),
            "all_entity_mass_in_full":(full_p * entity[:,None]).sum(-1),
            "full_top_position":scores.argmax(-1), "entity_top_position":entity_scores.argmax(-1)}


def measure(model, tg, enc, batch, device):
    sequences, definitions = zip(*batch)
    entries = [dict(c) for chars in definitions for c in chars]
    sources = [i for i, chars in enumerate(definitions) for _ in chars]
    b, t = len(batch), max(map(len,sequences))
    if t > model.cfg["context"]:
        raise ValueError("teacher-forced input exceeds model context")
    ids = torch.full((b,t),tg.EOS,dtype=torch.long,device=device)
    for i, seq in enumerate(sequences):
        ids[i,:len(seq)] = torch.tensor(seq,device=device)
    idx = torch.tensor(sources,device=device)
    queries = torch.tensor([c["query_position"] for c in entries],device=device)
    targets = torch.tensor([c["gold_id"] for c in entries],device=device)
    entity_np = np.zeros((len(entries),t),dtype=bool)
    gold_np = np.zeros_like(entity_np)
    for i,c in enumerate(entries):
        entity_np[i,c["source_keys"]] = True
        gold_np[i,c["target_keys"]] = True
    entity, gold = (torch.as_tensor(m, device=device) for m in (entity_np,gold_np))
    heads = defaultdict(list)
    with ExitStack() as hooks:
        for block in model.blocks:
            capture = {}
            def capture_mask(module, args, cap=capture):
                cap["mask"] = args[1]
            def capture_q(module, args, value, cap=capture):
                cap["q"] = value
            def capture_k(module, args, value, cap=capture, blk=block):
                q = cap.pop("q").reshape(b,t,blk.heads,blk.width)
                k = value.reshape(b,t,blk.heads,blk.width)
                readings = head_readout(q,k,cap.pop("mask"),idx,queries,entity,gold,blk.scale)
                for field, tensor in readings.items():
                    heads[field].append(tensor)
            hooks.enter_context(block.register_forward_pre_hook(capture_mask))
            hooks.enter_context(block.q.register_forward_hook(capture_q))
            hooks.enter_context(block.k.register_forward_hook(capture_k))
        logits = model(ids)[idx,queries].float()
    if not torch.isfinite(logits).all():
        raise ValueError("nonfinite model logits")
    ce = torch.nn.functional.cross_entropy(logits,targets,reduction="none").tolist()
    ranks = (1+(logits > logits.gather(1,targets[:,None])).sum(1)).tolist()
    predictions = logits.argmax(1).tolist()
    for i,(c,pred) in enumerate(zip(entries,predictions,strict=True)):
        seq = sequences[sources[i]]
        whole = set(c["whole_gold_keys"])
        if pred == c["gold_id"]:
            outcome = "correct"
        elif any(seq[p] == pred for p in whole):
            outcome = "other_character_of_gold_name"
        elif any(seq[p] == pred for p in c["source_keys"]):
            outcome = "other_entity_character"
        else:
            outcome = "outside_evidence_names"
        c.update(gold_ce=ce[i], gold_vocab_rank=ranks[i], predicted_id=pred,
                 predicted_character=enc.decode([pred]) if pred >= 2 else ("<BOS>" if pred==tg.BOS else "<EOS>"),
                 prediction_class=outcome)
    arrays = {field:torch.stack(values,dim=1).cpu().numpy() for field,values in heads.items()}
    if any(not np.isfinite(x).all() for x in arrays.values()):
        raise ValueError("nonfinite attention readings")
    return entries, arrays


def in_positions(top, rows, field):
    result = np.zeros(top.shape, dtype=bool)
    for i,r in enumerate(rows):
        result[i] = np.isin(top[i], r[field])
    return result


def summarize(rows, arrays):
    full, source = arrays["full_top_position"], arrays["entity_top_position"]
    full_hit = in_positions(full,rows,"target_keys")
    source_hit = in_positions(source,rows,"target_keys")
    whole = in_positions(source,rows,"whole_gold_keys")
    same_char = in_positions(source,rows,"same_char_wrong_source_keys")
    in_entity = in_positions(full,rows,"source_keys")
    adjacent = np.stack([np.logical_or.reduce([abs(source[i]-p)==1 for p in r["target_keys"]])
                         for i,r in enumerate(rows)]) & whole & ~source_hit
    metrics = {"full_target_mass":arrays["full_mass"],"entity_target_mass":arrays["entity_mass"],
               "all_entity_mass_in_full":arrays["all_entity_mass_in_full"],
               "full_top1_hit":full_hit, "entity_top1_hit":source_hit, "full_top1_outside_entities":~in_entity,
               "entity_top1_wrong_offset_in_gold_name":whole & ~source_hit,
               "entity_top1_adjacent_in_gold_name":adjacent, "entity_top1_competing_name":~whole,
               "entity_top1_wrong_position_same_character":same_char}
    full_chance = np.array([len(r["target_keys"])/(r["query_position"]+1) for r in rows])
    src_chance = np.array([len(r["target_keys"])/len(r["source_keys"]) for r in rows])
    ce = np.array([r["gold_ce"] for r in rows])
    buckets=defaultdict(list)
    for i,r in enumerate(rows):
        first = "first" if r["char_offset"]==0 else "next"
        family = r["kind"] if r["kind"] in ("copy","ordinal") else "role"
        duplicate = "multiple" if len(r["whole_gold_starts"])>1 else "single"
        shared = "shared" if r["same_char_wrong_source_keys"] else "unique"
        nested = r["literal_occurrences_in_question"] > len(r["whole_gold_starts"])
        for key in {"all", f"kind/{r['kind']}", f"phase/{first}", f"kind_phase/{r['kind']}/{first}",
                    f"family_phase/{family}/{first}", f"whole_mentions/{duplicate}",
                    f"gold_substring_elsewhere/{nested}", f"source_character/{shared}",
                    f"profile/{r['profile']}", f"name_length/{len(r['answer'])}"}:
            buckets[key].append(i)
    out={}
    for name, ix in sorted(buckets.items()):
        # Each matrix in the report is indexed [zero-based layer][zero-based head].
        hits = source_hit[ix]
        head_values={k:np.mean(v[ix],axis=0,dtype=np.float64).tolist() for k,v in metrics.items()}
        for condition, mask in (("hit",hits),("miss",~hits)):
            count=mask.sum(0)
            values=(mask*ce[ix,None,None]).sum(0)/np.maximum(1,count)
            head_values[f"ce_if_entity_top1_{condition}"]=np.where(count,values,None).tolist()
            head_values[f"n_entity_top1_{condition}"]=count.tolist()
        selected=[rows[i] for i in ix]
        out[name]={"chars":len(ix), "rows":len({r["id"] for r in selected}),
                   "scenes":len({r["scene"] for r in selected}),
                   "mean_teacher_forced_gold_ce":ce[ix].mean(),
                   "prediction_counts":dict(Counter(r["prediction_class"] for r in selected)),
                   "full_uniform_target_chance":full_chance[ix].mean(),
                   "entity_uniform_target_chance":src_chance[ix].mean(), "heads":head_values}
    toplist=[]
    for key in ("all","family_phase/copy/first","family_phase/copy/next","family_phase/role/first","family_phase/role/next"):
        cell=out[key]
        delta=np.array(cell["heads"]["full_target_mass"])-cell["full_uniform_target_chance"]
        for idx in np.argsort(-delta,axis=None,kind="stable")[:3]:
            l,h=np.unravel_index(idx,delta.shape)
            toplist.append(dict(condition=key,layer=int(l),head=int(h),full_mass_minus_chance=float(delta[l,h]),
                                full_top1=cell["heads"]["full_top1_hit"][l][h],
                                entity_mass=cell["heads"]["entity_target_mass"][l][h]))
    return {"by_condition":out,"exploratory_top3_by_full_mass_minus_chance":toplist,
            "whole_mention_count_by_row":dict(Counter(len(r["whole_gold_starts"]) for r in rows if r["char_offset"]==0))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("selection","model","persona","out"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--tools",type=Path,default=ROOT/"tools")
    p.add_argument("--device",default="cuda")
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--limit-scenes",type=int,default=0,help="first N frozen scenes for smoke only")
    a=p.parse_args()
    if a.batch_size<=0 or not 0<=a.limit_scenes<=100:
        p.error("invalid batch size or scene limit")
    rows=samples(a.selection,a.limit_scenes)
    sys.path.insert(0,str(a.tools))
    import torch_gpt as tg
    import torch_train as training
    inputs={k:sha(v) for k,v in {"checkpoint":a.model,"persona":a.persona,"registry":a.selection/"selection.json",
            "cases":a.selection/"train-binding.jsonl","script":Path(__file__),"alignment":Path(objective.__file__),
            "train_binding_course":Path(objective.__file__).with_name("train_binding_course.py"),
            "torch_gpt":Path(tg.__file__),"torch_train":Path(training.__file__)}.items()}
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).to(a.device).eval()
    model.load_flat(flat)
    del flat
    enc=tg.Encoder(vocab)
    prefix=training.PREFIX.format(**json.loads(a.persona.read_bytes()))
    cases=[geometry(row,enc,prefix,training.encode_row) for row in rows]
    a.out.mkdir(parents=True,exist_ok=False)
    def save(name,data):
        (a.out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")
    save("inputs.json",{"schema":"teacher-forced-name-attention-v1","sha256":inputs,"device":a.device,
         "torch":str(torch.__version__),"batch_size":a.batch_size,"limit_scenes":a.limit_scenes,
         "config":cfg,"membership":"frozen training-file scenes; actual optimization exposure unknown",
         "positions":"zero-based token positions including BOS, persona, native tags and gold preceding characters",
         "keys":"entire causal prefix including current query; entity-only domain uses all and only annotated name characters",
         "target":"matching character offsets of complete gold entity mentions; nested substrings excluded",
         "chance":"uniform key choice within each causal or entity domain; average over answer characters",
         "tie_policy":"top1 chooses earliest valid position on an exact tie; vocabulary rank is 1 + count strictly greater",
         "axes":"heads.npz arrays [character_index, layer, head], all zero-based; raw.jsonl links character_index",
         "averaging":"each answer character has equal weight within its bucket"})
    records, parts = [], defaultdict(list)
    with torch.inference_mode(),(a.out/"raw.jsonl").open("x",encoding="utf8",newline="\n") as f:
        for i in range(0,len(cases),a.batch_size):
            entries, heads=measure(model,tg,enc,cases[i:i+a.batch_size],a.device)
            for r in entries:
                r["character_index"]=len(records)
                records.append(r)
                f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
            for key,value in heads.items():
                parts[key].append(value)
            if i%(10*a.batch_size)==0:
                print(f"rows={min(i+a.batch_size,len(cases))}/{len(cases)}",flush=True)
    arrays={k:np.concatenate(v) for k,v in parts.items()}
    np.savez_compressed(a.out/"heads.npz",**arrays)
    report=summarize(records,arrays)
    report["raw_sha256"]={k:sha(a.out/k) for k in ("raw.jsonl","heads.npz","inputs.json")}
    save("summary.json",report)
    print(f"completed rows={len(rows)} chars={len(records)}",flush=True)


if __name__=="__main__":
    main()
