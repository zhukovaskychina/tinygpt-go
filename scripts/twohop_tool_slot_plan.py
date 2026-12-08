"""A six-row, training-only replacement policy for the existing supplementary tool trajectories."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random


SUPPLEMENT_SHA = "ca0dbad1b6b6f6d7e82a1b41ddb4e05243a6225cbdc8080c8294b37bc82d2d57"
DONORS = frozenset(("tools-add", "tools-mul", "tools-time"))


def sha(path):
    with Path(path).open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def bucket(row):
    task = row["task"]
    if task not in ("three-math", "temp-hotter-weather"):
        return None
    turns = row["messages"]
    calls = [json.loads(m["content"].removeprefix("调用：")) for m in turns[1::2] if m["content"].startswith("调用：")]
    if len(turns) != 12 or len(calls) != 3:
        raise ValueError("supplemental trajectory has invalid call depth")
    if task == "three-math":
        if [c["name"] for c in calls] != ["multiply", "add", "multiply"]:
            raise ValueError("invalid three-step arithmetic")
        previous = int(turns[6]["content"].removeprefix("结果："))
        if previous != calls[2]["arguments"]["a"]:
            raise ValueError("incorrect carried operand in native training trajectory")
        digits = len(str(abs(previous)))
        return (task, f"final-carry-{digits}d") if digits in (3,4) else None
    if [c["name"] for c in calls] != ["get_temperature", "get_temperature", "get_weather"]:
        raise ValueError("unexpected weather tool sequence")
    first, second = (int(turns[i]["content"].removeprefix("结果：")) for i in (2,6))
    expected = 0 if first > second else 1
    if first == second or calls[2]["arguments"]["city"] != calls[expected]["arguments"]["city"]:
        raise ValueError("incorrect hotter city in native training trajectory")
    signs = "mixed" if min(first,second) < 0 <= max(first,second) else "both-negative" if max(first,second)<0 else "nonnegative"
    return task, f"winner-{expected+1}/{signs}"


class ToolSlotPlan:
    """Call once per update on the six native supplementary samples, in the baseline sampler's order."""
    def __init__(self, supplement, seed=42):
        self.path = Path(supplement)
        if sha(self.path) != SUPPLEMENT_SHA:
            raise ValueError("tool supplement identity changed")
        with self.path.open("rb") as file:
            self.rows = list(map(json.loads, file))
        self.pool = defaultdict(list)
        for i,r in enumerate(self.rows):
            key = bucket(r)
            if key is not None:
                self.pool[key].append(i)
        self.math = sorted(k for k in self.pool if k[0]=="three-math")
        self.weather = sorted(k for k in self.pool if k[0]=="temp-hotter-weather")
        if len(self.math)!=2 or len(self.weather)!=6:
            raise ValueError("a targeted task stratum is empty")
        self.rng = random.Random(f"twohop-tool-six-v1/{seed}")
        self.bags = {}
        self.replaced = 0
        self.step = 0
        self.counts = Counter()

    def _pick(self, target, blocked):
        if not any(i not in blocked for i in self.pool[target]):
            raise ValueError("no independent eligible supplemental row")
        bag = self.bags.setdefault(target, [])
        while True:
            if not bag:
                bag.extend(self.pool[target])
                self.rng.shuffle(bag)
            i = bag.pop()
            if i not in blocked:
                return i

    def draw(self, step, baseline):
        if step != self.step + 1 or len(baseline) != 6:
            raise ValueError("expected one complete, sequential six-sample update")
        self.step = step
        result = []
        taken = {i for key,i in baseline}
        for key, i in baseline:
            row = self.rows[i]
            if key != (row["tool_family"], row["tool_cell"]):
                raise ValueError("baseline row and native label disagree")
            if row["task"] in DONORS:
                # Each two eligible replacements give one to each task. Within task, rotate all target strata.
                candidates = self.math if self.replaced % 2 == 0 else self.weather
                target = candidates[(self.replaced // 2) % len(candidates)]
                i = self._pick(target, taken)
                row = self.rows[i]
                key = row["tool_family"], row["tool_cell"]
                self.replaced += 1
                self.counts["/".join(target)] += 1
            taken.add(i)
            result.append((key,i))
        return result

    def apply_to_batch(self, step, selected, baseline, supplement):
        """Apply just after native sampling and before any update, retaining true row-family metadata."""
        if len(selected)!=120 or selected[-6:]!=[(supplement,i) for key,i in baseline]:
            raise ValueError("expected 114 non-supplementary samples followed by the native six")
        bonus = self.draw(step, baseline)
        return [*selected[:-6], *((supplement,i) for key,i in bonus)], bonus


class ToolSampler:
    """Drop-in K training sampler. The caller increments tally only after the optimizer commits."""
    def __init__(self, path, seed):
        import g_role_trainer
        self.base = g_role_trainer.SupplementSampler(path,seed)
        self.plan = ToolSlotPlan(path,seed)
        self.tally = Counter()
        self.last_control = []

    def draw(self):
        self.last_control = self.base.draw()
        return self.plan.draw(self.plan.step+1,self.last_control)

    def statistics(self):
        return {"supplement_rows_consumed_by_cell":{"/".join(k): self.tally[k] for k in self.base.rows},
                "supplement_epochs_by_cell":{"/".join(k):self.tally[k]/len(v) for k,v in self.base.rows.items()},
                "supplement_repair_eligible_slots_drawn":self.plan.replaced,
                "supplement_repair_priority_draws":dict(self.plan.counts),
                "supplement_policy":"twohop-tool-six-v1"}
