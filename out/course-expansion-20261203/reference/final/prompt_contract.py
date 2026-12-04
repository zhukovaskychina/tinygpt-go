"""Shared offline prompt normalization; never adds task tags or routes a model.

Only the six historical task labels at the beginning are recognized. Unknown
bracketed headings and labels quoted inside ordinary questions remain content.
"""
import re

TASK_LABELS = ('【对话】', '【作文】', '【解题】', '【推理】', '【工具】', '【推导】')
_LEADING_TASK_LABEL = re.compile(r'^\s*(?:' + '|'.join(map(re.escape, TASK_LABELS)) + r')\s*')


def strip_task_labels(text: str) -> str:
    """Remove repeated known leading labels and their surrounding whitespace.

    Text without a known leading label is returned exactly, including whitespace.
    """
    while True:
        match = _LEADING_TASK_LABEL.match(text)
        if match is None:
            return text
        text = text[match.end():]


def has_task_label(text: str) -> bool:
    return _LEADING_TASK_LABEL.match(text) is not None


def normalize_messages(messages) -> list[dict]:
    """Return a fresh list and fresh messages; only user content is normalized."""
    return [dict(message, content=strip_task_labels(message['content']))
            if message['role'] == 'user' else dict(message) for message in messages]


def validate_task_tag_free(messages) -> None:
    for index, message in enumerate(messages):
        if message['role'] == 'user' and has_task_label(message['content']):
            raise ValueError(f'messages[{index}]: leading task label remains in user content')
