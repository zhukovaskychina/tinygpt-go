"""Independently reconstruct the four native next-token labels over the complete 6,000-update registration."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys

from verify_boundary_four_sampler import interpret
from visit_name_boundary_loss import Course, encode_decision, chosen_losses, sha

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/reasoning-diagnostics/name-end-boundary-v1/train.jsonl"
WEIGHT = ROOT / "out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-025654-anchored-role-repair-1024.json"
PERSONA = ROOT / "out/per-visit-mixed-name-errors-20261202-v1/boundary-pack/persona.json"
OUT = ROOT / "out/name-end-boundary-objective-independent-20261202-v1"
sys.path.insert(0, str(ROOT / "tools"))
import torch
import torch_gpt as tg
import torch_train as tt


def check(value, why):
    if not value:
        raise ValueError(why)


def test_tensor():
    torch.manual_seed(2391)
    vocab = 4161
    prefixes = [(11, 12), (14, 15, 19, 20, 21), (9, 15, 7), (10, 14, 8, 12)]
    gold = [3661, 42, 302, 302]
    table = torch.randn(4, 5, vocab, dtype=torch.float32, requires_grad=True)
    def forward(ids):
        for i, prefix in enumerate(prefixes):
            check(ids[i, :len(prefix)].tolist() == list(prefix), "prefix corrupted")
        return table
    actual = chosen_losses(torch, forward, list(zip(prefixes, gold)), "cpu")
    actual.mean().backward()
    ref = torch.zeros_like(table, dtype=torch.float64)
    nll = []
    for i, prefix in enumerate(prefixes):
        p = len(prefix) - 1
        x = table.detach()[i, p].double()
        nll.append((x.logsumexp(0) - x[gold[i]]).item())
        ref[i, p] = x.softmax(0)
        ref[i, p, gold[i]] -= 1
        ref[i, p] /= 4
    err_loss = (torch.tensor(nll, dtype=torch.float64) - actual.detach().double()).abs().max().item()
    err_grad = (ref - table.grad.double()).abs().max().item()
    check(err_loss < 2e-6 and err_grad < 4e-8 and torch.count_nonzero(table.grad[ref==0]) == 0,
          "manual full-vocabulary CE or mean gradient mismatch")
    return dict(vocabulary=vocab, prefix_lengths=list(map(len, prefixes)), max_loss_error=err_loss,
                max_gradient_error=err_grad, non_selected_position_nonzero_grads=int(torch.count_nonzero(table.grad[ref==0])))


def main():
    torch.set_num_threads(1)
    check(sha(WEIGHT) == "8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b", "unexpected tokenizer")
    with WEIGHT.open(encoding="utf8") as f:
        header = json.loads(f.read(45000).split(', "weights":', 1)[0] + "}")
    enc = tg.Encoder(header["vocabulary"])
    persona = tt.PREFIX.format(**json.loads(PERSONA.read_bytes()))
    course = Course(SOURCE)
    digest = hashlib.sha256()
    counts = Counter()
    interaction = Counter()
    strata = Counter()
    families = set()
    draws = set()
    for step in range(1, 6001):
        records = course.rows(step)
        facts = [interpret(r["question"]) for r in records]
        ans = [q[-1] for q in facts]
        check(ans[0] == ans[1][:-1] and ans[2] == ans[3] and ans[2] not in ans[:2], "printed answer differs")
        check(all(x[:3] == facts[j % 2][:3] for j, x in enumerate(facts)), "mismatched physical fact")
        width = len(ans[0])
        goal_period = step % 4 in (1, 2)
        markers = (True, False, goal_period, goal_period)
        prefixes = []
        check(width == 2 + (step + 1) % 2, "wrong boundary length pair")
        task = "copy" if "照抄" in facts[0][3] else "position" if "比字" in facts[0][3] else "role"
        where = "left" if facts[0][0] == ans[0] else "right"
        strata[width,task,where,facts[0][2]] += 1
        for i, r in enumerate(records):
            end = markers[i]
            lead = ans[i] if end else ans[i][:-1]
            gold = "。" if end else ans[i][-1]
            prefix, tok = encode_decision(r, enc, persona, tt.encode_row, header["config"]["context"], tg.EOS)
            check(tuple([tg.BOS]+enc.encode(persona+"问："+r["question"]+"\n答：答案："+lead)) == prefix and
                  tok == enc.encode(gold)[0] and r["answer"] == ans[i], "teacher-forced prefix or gold offset mismatch")
            prefixes.append(lead)
            expected_role = ("focus" if i < 2 else "partner") + ("-period" if end else "-suffix")
            check(expected_role == r["decision_role"], "incorrect objective category")
            counts[expected_role] += 1
            interaction[f"{width}/{task}/{expected_role}"] += 1
            draws.add(r["source_idx"])
            digest.update(struct.pack("<IIIII", step, i, r["source_idx"], len(prefix), tok))
        check(prefixes[0] == prefixes[1] and prefixes[2] == prefixes[3], "answer-side prefix differs across worlds")
        families.add(records[0]["boundary_family"])
        if step % 24 == 0:
            check(len(strata) == 24 and set(strata.values()) == {1}, "unbalanced local 24-draw block")
            strata.clear()
    check(len(draws) == 7680 and len(families) == 160 and set(counts.values()) == {6000}, "unbalanced or missing coverage")
    result = dict(source_sha256=sha(SOURCE), tokenizer_checkpoint_sha256=sha(WEIGHT), persona_sha256=sha(PERSONA),
                  objective_sha256=sha(Path(__file__).with_name("visit_name_boundary_loss.py")), verifier_sha256=sha(Path(__file__)),
                  rows=24000, unique_source_rows=len(draws), families=len(families), balanced_24_update_blocks=250,
                  classes=dict(counts), length_task_role=dict(sorted(interaction.items())), native_decision_trace_sha256=digest.hexdigest(),
                  tensor=test_tensor())
    OUT.mkdir(exist_ok=False)
    p = OUT / "registration.json"
    p.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    print(sha(p), flush=True)


if __name__ == "__main__":
    main()
