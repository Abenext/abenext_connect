import unittest
from abenext_connect import central_contract_candidate as p,entitlements

class CandidateContractTests(unittest.TestCase):
    def test_bound_scope_and_expiry(self):
        q=p.request("a"*64,"b"*64,"c"*64,"server-customer","connect.whatsapp","send","d"*64,"e"*64)
        g={**q,"decision":"allow","issued_at":1000,"expires_at":1100,"grant_id":"f"*64,"reservation_id":"1"*64,"revocation_epoch":1}
        self.assertEqual(p.validate_candidate_grant(q,g,1050,signature_verified=True)["expires_at"],1100)
        for change in ({"company_scope":"9"*64},{"nonce":"9"*64},{"expires_at":1200},{"decision":"deny"}):
            with self.assertRaises(ValueError):p.validate_candidate_grant(q,{**g,**change},1050,signature_verified=True)
        with self.assertRaises(ValueError):p.validate_candidate_grant(q,g,1050)
        self.assertFalse(entitlements.scoped_available("connect.whatsapp","b"*64,"c"*64))
    def test_ai_task(self):
        q=p.request("a"*64,"b"*64,"c"*64,"server-customer","connect.intelligence","ai_draft","d"*64,"e"*64)
        task=p.bot_task(q,"Hours?",[{"question":"Hours?","answer":"9 to 5"}])
        self.assertEqual(task["output_mode"],"human_review_only")
        self.assertNotIn("recipient",task)
        with self.assertRaises(ValueError):p.bot_task({**q,"action":"send"},"Hours?",[])
        self.assertEqual(p.settlement("a"*64,"b"*64,"unknown")["outcome"],"unknown")
