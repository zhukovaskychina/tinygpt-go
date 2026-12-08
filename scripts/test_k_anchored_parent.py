"""Verify S early-success admission, regression rejection, filtered pairs and teacher-token accounting."""
from collections import Counter
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from k_anchored_parent import check_draw_trace,check_gate_sequence


class SParent(unittest.TestCase):
    def test_first_succeeded_gate_or_reject(self):
        passing={"candidate_eligible":True,"hard_failures":[],"repair_only_remaining":False}
        still={"candidate_eligible":False,"hard_failures":["matrix/run1/tools"],"repair_only_remaining":True}
        failed={"candidate_eligible":False,"hard_failures":["retention/matched/familiar/left-right"],"repair_only_remaining":False}
        check_gate_sequence([128],{128:passing},128)
        check_gate_sequence([128,512],{128:still,512:passing},512)
        check_gate_sequence([128,512,1024],{128:still,512:still,1024:passing},1024)
        for sequence,records,chosen in (([128],{128:failed},128),([128,512],{128:failed,512:passing},512),
            ([128,512],{128:passing,512:passing},512),([128,512],{128:still,512:passing},128),([0],{0:passing},0)):
            with self.subTest(sequence=sequence,chosen=chosen),self.assertRaises(ValueError):check_gate_sequence(sequence,records,chosen)

    def test_failed_closed_on_tampered_source_or_teacher_counts(self):
        keys=["binding","other","replay","supplement"];quotas=dict(zip(keys,(12,30,54,24)))
        rows=[(0,i%2) for i in range(12)]+[(1,0)]*30+[(2,i) for i in range(54)]+[(3,0)]*24
        caps=["chat"]*14+["tools"]*8+["other"]*32
        counts={"parent":42,"tools":32,"chat":14};denom={"binding":2,"other":1,"replay":54,"supplement":1};sizes={**denom,"binding":3}
        mask_sizes={k:[1]*m for k,m in sizes.items()};groups={0:"kept",1:"kept"}
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"draws.bin";b=b"".join(struct.pack("<BI",*d) for d in rows);p.write_bytes(b)
            rec={"ordered_draws_sha256":hashlib.sha256(b).hexdigest(),"source_rows_consumed":quotas,
                 "effective_source_epochs":{k:v/denom[k] for k,v in quotas.items()},"old_cap_consumed":dict(Counter(caps)),
                 "teacher_total_tokens":counts,"teacher_correct_tokens":counts,"total_tool_rows_consumed":32,"total_replay_rows_consumed":78,
                 "supplement_rows_consumed_by_cell":{"valid":24}}
            def verify(d):check_draw_trace(p,{1:d},keys,sizes,denom,quotas,caps,dict(Counter(caps)),groups,mask_sizes)
            verify(rec)
            with self.assertRaises(ValueError):verify({**rec,"teacher_total_tokens":{**counts,"tools":31}})
            with self.assertRaises(ValueError):verify({**rec,"effective_source_epochs":{**rec["effective_source_epochs"],"binding":4}})
            p.write_bytes(struct.pack("<BI",0,2)+b[5:])
            with self.assertRaises(ValueError):verify(rec)


if __name__=="__main__":unittest.main()
