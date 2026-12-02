import unittest
from dataclasses import asdict
from abenext_connect.finance import master_preflight as p,master_changes as m

class PreflightTests(unittest.TestCase):
    def test_frozen_and_candidate(self):
        scope=m.CompanyScope("cfg","company")
        draft=m.prepare_change(scope,"Customer","Add","ref",requested_by="Administrator",name="New")
        result={"change":asdict(draft),"digest":draft.digest}
        change=p.restore(result,scope,"Administrator","reviewer")
        xml='<QBXML><QBXMLMsgsRs><CustomerQueryRs requestID="read" statusCode="500"/></QBXMLMsgsRs></QBXML>'
        candidate=p.candidate(change,xml,"read","write")
        self.assertFalse(candidate["dispatch_enabled"])
        self.assertFalse(candidate["provider_acknowledged"])
        self.assertEqual(len(candidate["candidate_digest"]),64)
        with self.assertRaises(ValueError):p.restore(result,scope,"Administrator","Administrator")
    def test_stale(self):
        scope=m.CompanyScope("cfg","company")
        source=m.MasterIdentity(scope,"Customer","80000-1","123","Old")
        draft=m.prepare_change(scope,"Customer","Mod","ref",requested_by="Administrator",name="New",source=source)
        change=p.restore({"change":asdict(draft),"digest":draft.digest},scope,"Administrator","reviewer")
        xml='<QBXML><QBXMLMsgsRs><CustomerQueryRs requestID="read" statusCode="0"><CustomerRet><ListID>80000-1</ListID><EditSequence>124</EditSequence><Name>Old</Name><IsActive>true</IsActive></CustomerRet></CustomerQueryRs></QBXMLMsgsRs></QBXML>'
        with self.assertRaises(ValueError):p.verify_primary(change,xml,"read")
