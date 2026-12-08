"""Training-only bridge span adapter for the original QK and value-identity losses."""
from collections import Counter

import name_attention_objective as qk
import name_value_identity as value
from train_char_identity_tools import Corpus


def bridge_alignment(row, encoder, prefix, ids, mask, inspect):
    question, gold, facet = row["question"], row["answer"], row["facet"]
    parsed = inspect(question)
    if facet.startswith("copy_"):
        family = "copy"
    elif facet.startswith("probe_"):
        family = "probe"
    elif facet in ("yes", "no", "unknown"):
        family = "label"
    else:
        family = facet
    if (row["split"] != "train" or row["task"] != "entity-bridge" or
            (parsed.family, parsed.gold) != (family, gold) or
            row["messages"] != [{"role":"user","content":question},
                                {"role":"assistant","content":f"答案：{gold}。"}]):
        raise ValueError("bridge source supervision disagrees with the printed question/answer")
    spans, gold_spans = parsed.spans, parsed.gold_spans
    if ([list(s) for s in spans] != row["evidence_name_spans"] or
            [list(s) for s in gold_spans] != row["gold_name_spans"] or
            any(not (0 <= a < b <= len(question) and b-a <= 4) for a,b in spans) or
            any(b > c for (_,b),(c,_) in zip(spans,spans[1:]))):
        raise ValueError("invalid bridge name boundaries")
    if gold in qk.LABELS:
        if gold_spans:
            raise ValueError("a class label must have no source target")
        return None
    expected = [(a,b) for a,b in spans if question[a:b] == gold]
    if not expected or expected != gold_spans:
        raise ValueError("a unique answer must match all complete gold mentions")
    user = 1 + len(encoder.encode(prefix+"问："))
    answer = user + len(encoder.encode(question+"\n答：答案："))
    gold_ids = list(encoder.encode(gold))
    if (len(encoder.encode(question)) != len(question) or len(gold_ids) != len(gold) or
            list(ids[user:user+len(question)]) != list(encoder.encode(question)) or
            list(ids[answer:answer+len(gold)]) != gold_ids or
            list(mask[answer:answer+len(gold)]) != [True]*len(gold) or any(mask[user:user+len(question)]) or
            any(list(ids[user+a:user+b]) != gold_ids for a,b in expected)):
        raise ValueError("bridge Unicode offsets or teacher forcing differ from actual model tokens")
    return answer-1,len(gold),[user+i for a,b in spans for i in range(a,b)],[user+a for a,b in expected]


class BridgeObjective(value.Objective):
    def __init__(self, qk_weight, value_weight, inspect):
        super().__init__(qk_weight, value_weight, 1, -2, 0)
        self.inspect = inspect

    def corpus(self, path, encoder, prefix, encode, max_seq):
        targets = qk.Index()
        checked = Counter()
        def annotated(row, enc, pre):
            ids,mask = encode(row,enc,pre)
            if row.get("task") == "entity-bridge":
                key = "/".join((row["stage"],row["facet"]))
                target = bridge_alignment(row,enc,pre,ids,mask,self.inspect)
                checked[key] += 1
            else:
                key = row.get("task")
                target = qk.alignment(row,enc,pre,ids,mask)
            targets.append(target,key)
            return ids,mask
        src = Corpus(path,encoder,prefix,annotated,max_seq)
        src.name_alignment = targets
        src.checked_bridge_rows = checked
        return src

    def prepare(self, model, sources):
        for src in sources[:4]:
            if sum(src.checked_bridge_rows.values()) != len(src) or not src.name_alignment.rows:
                raise ValueError(f"bridge source contains unrecognized rows or zero eligible gold names: {src.path}")
        return {**super().prepare(model,sources), "attention_head_zero_based":self.head,
                "bridge_checked_by_facet":[dict(s.checked_bridge_rows) for s in sources[:4]]}
