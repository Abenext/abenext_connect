import unittest
from copy import deepcopy
from abenext_connect.intelligence import approval_policy as a
from abenext_connect.intelligence.draft_policy import empty_review
from abenext_connect.finance.online_review import duplicate_result

class AccountingApprovalGuardTests(unittest.TestCase):
    def test_frozen_approval_evidence(self):
        payload=empty_review("Bank Statement")
        validation={"posting_enabled":False,"online_transaction_check":{"matches":["42"]}}
        args=("cfg",3,"a"*64,"",validation)
        digest=a.freeze(payload,*args)
        self.assertTrue(a.verify_frozen_decision(payload,deepcopy(payload),*args,digest))
        changed=deepcopy(payload);changed["fields"]["Institution"]="Different bank"
        for current,submitted in ((changed,payload),(payload,changed)):
            with self.assertRaises(ValueError):a.verify_frozen_decision(current,submitted,*args,digest)
        validation["online_transaction_check"]["matches"]=[]
        with self.assertRaises(ValueError):a.verify_frozen_decision(payload,payload,*args,digest)

    def test_independent_reviewer(self):
        self.assertTrue(a.independent("reviewer","Administrator","reviewer"))
        self.assertFalse(a.independent("Administrator","Administrator","Administrator"))
        self.assertFalse(a.independent("outsider","Administrator","reviewer"))

    def test_duplicate_response_fail_closed(self):
        candidate={"entity":"Invoice","reference":"INV-1"}
        for response in ({"QueryResponse":{"totalCount":1}},{"QueryResponse":{"Bill":[]}},
                         {"QueryResponse":{"Invoice":[{"Id":"42","DocNumber":"OTHER"}]}}):
            with self.assertRaises(ValueError):duplicate_result(response,candidate)
