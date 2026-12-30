# Copyright (c) 2026 Jonathan Yantis. MIT. Results CC BY 4.0.
"""Check sender receipt times and reuse the independent radio and sink ledger."""
import json
import sys
from unittest.mock import patch

import stagger as s
import audit_cold as ac
import cold


class Witness(ac.Witness):
    def check(self,row):
        scores = super().check(row)
        for start,turns,_ in self.dialogues:
            close = start+s.H
            if close<=s.START:continue
            for p in turns:
                t = self.decoded.get(self.proof.get(p),close)
                if self.sent.get(p,close)<s.START<=t<close and t<=s.LIMIT:
                    self.count['pending_180']+=1
        assert self.count['pending_180']==row['pending_180']
        return scores


def audit(arm,mode,seed):
    with (patch.object(cold,'wrap',s.wrap),patch.object(cold,'stats',s.measure),
          patch.object(ac,'Witness',Witness)):
        return ac.audit(arm,mode,seed)


if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1],sys.argv[2],int(sys.argv[3])),sort_keys=True))
