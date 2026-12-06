"""Reuse checked provenance logic after root reads the final91 new questions."""
from pathlib import Path
s=Path('out/balanced-course-training-20261203/review_v8_new_questions_first92_root.py').read_text(encoding='utf-8')
s=s.replace('first92-frozen-v1','last91-frozen-v1').replace('af86a0691763e6ee542d6474a808277e11fdbf2431313f988b478a76c48c68f8','541e12ec2b9922b48af5b2a1a9b80783ba55f94a8b2d6eea57e1ad1a171089e3').replace('list(range(1,93))','list(range(93,184))')
s=s.replace('first92-root-new-query-review-v1','last91-root-new-query-review-v1').replace('reviews.actual92','reviews.actual91').replace('len(out)==92','len(out)==91').replace('reviewed=92,accepted=92','reviewed=91,accepted=91').replace('inheritances=92','inheritances=91').replace('new92 questions','new91 questions')
# Root read all new question/scope/brief/literal support/difference fields, not full unchanged bodies again.
start=s.index(" if x['parent_document_id']=='body-v8-plain-0012'")
end=s.index(' out.append',start)
s=s[:start]+s[end:]
exec(compile(s,__file__,'exec'))
