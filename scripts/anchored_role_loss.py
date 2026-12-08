"""Assistant-only supervised loss with a frozen teacher on training dialogs."""

import numpy as np
import torch
import torch.nn.functional as F


def response_loss(logits, targets, valid, teacher_logits, strength, temperature=2.0):
    """Give each row equal CE weight. Distill only positions the teacher gets right."""
    weights = valid.sum(dim=1).float().reciprocal()[:, None].expand_as(valid)[valid]
    gold = targets[valid]
    student = logits[valid].float()
    ce = (F.cross_entropy(student, gold, reduction="none") * weights).sum()
    if teacher_logits is None:
        return ce, 0, len(gold)
    teacher = teacher_logits[valid].detach().float()
    keep = teacher.argmax(dim=-1) == gold
    teacher_probs = F.softmax(teacher[keep] / temperature, dim=-1)
    student_log_probs = F.log_softmax(student[keep] / temperature, dim=-1)
    divergences = F.kl_div(student_log_probs, teacher_probs, reduction="none").sum(dim=-1)
    anchor = (divergences * weights[keep]).sum() * temperature ** 2
    return ce + strength * anchor, keep.sum().detach(), len(gold)


def batch_loss(model, teacher, samples, device, eos, strength):
    span = max(source.length(idx) for source, idx in samples)
    ids = np.full((len(samples), span), eos, dtype=np.int64)
    mask = np.zeros((len(samples), span), dtype=np.bool_)
    for j, (source, idx) in enumerate(samples):
        length, offset = source.length(idx), source.offsets[idx]
        ids[j, :length] = np.frombuffer(source.ids, dtype=np.uint32, count=length, offset=offset * 4)
        mask[j, :length] = np.frombuffer(source.mask, dtype=np.uint8, count=length, offset=offset)
    tokens = torch.from_numpy(ids).to(device)
    valid = torch.from_numpy(mask).to(device)[:, 1:]
    context = tokens[:, :-1]
    with torch.no_grad():
        teacher_logits = teacher(context) if teacher is not None else None
    return response_loss(model(context), tokens[:, 1:], valid, teacher_logits, strength)
