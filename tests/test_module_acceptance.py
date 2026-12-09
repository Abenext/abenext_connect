"""Offline acceptance fences: one regression group per C01–C11.

These tests do not connect to real providers, Frappe or customer records.
"""
import base64
import unittest

from abenext_connect import catalog, customer_scope, entitlements, module_readiness, portal_policy
from abenext_connect.finance import configuration
from abenext_connect.intelligence import draft_policy, intake_policy
from abenext_connect.files import sharefile_protocol
from abenext_connect.communications import reply_policy, email_policy, bot_policy, call_input
from abenext_connect.sync import reconcile


class ModuleAcceptance(unittest.TestCase):
    def test_C01_finance_configuration_does_not_authorize_posting(self):
        data={"business_name":"Demo","provider":"Online","company_hint":"Demo","frequency":"Manual",
              **{k:1 for k in configuration.MASTERS}}
        result=configuration.readiness(data)
        self.assertFalse(result["connection_verified"])
        self.assertFalse(result["financial_posting_enabled"])
        with self.assertRaises(ValueError):configuration.normalize({**data,"provider":"unknown"})

    def test_C02_documents_reject_mismatched_content_and_stale_revision(self):
        with self.assertRaises(ValueError):
            draft_policy.validate_original("sample.pdf",base64.b64encode(b"not a pdf").decode())
        with self.assertRaises(ValueError):draft_policy.require_revision(2,1)
        self.assertNotEqual(draft_policy.draft_key("a","r","d"),draft_policy.draft_key("b","r","d"))

    def test_C03_intake_requires_same_screened_evidence(self):
        self.assertTrue(intake_policy.can_promote("Screening","t","t","r","r","d","d"))
        self.assertFalse(intake_policy.can_promote("Screening","t","t","r","old","d","d"))
        self.assertFalse(intake_policy.can_promote("Screening","t","t","r","r","d","other"))
        self.assertFalse(intake_policy.allowed(5,0,0))
        with self.assertRaises(ValueError):draft_policy.require_ocr_review_state("Screening rejected",True)

    def test_C04_sharefile_requires_fixed_origin_and_nonrepeating_path(self):
        self.assertEqual(sharefile_protocol.origin("demo","sf-api.com"),"https://demo.sf-api.com")
        with self.assertRaises(ValueError):sharefile_protocol.origin("demo.evil","sf-api.com")
        with self.assertRaises(ValueError):sharefile_protocol.mapping_path(["folder-1","folder-1"])

    def test_C05_whatsapp_consent_and_delivery_state(self):
        with self.assertRaises(ValueError):reply_policy.prepare("+12025550123","Hello","ref",False)
        self.assertFalse(reply_policy.service_window(0,86400))
        self.assertEqual(reply_policy.delivery_state("Prepared - blocked","queued","Succeeded"),"Delivery pending")
        self.assertEqual(reply_policy.delivery_state("Prepared - blocked","delivered","Succeeded",False),"Review required")

    def test_C06_email_requires_exact_received_account(self):
        row={"email_account":"mail-a","sent_or_received":"Received","communication_medium":"Email","communication_type":"Communication",
             "message_id":"id","sender":"sender@example.test","subject":"Example","text_content":"Synthetic"}
        self.assertEqual(email_policy.evidence(row,"mail-a")["body"],"Synthetic")
        with self.assertRaises(ValueError):email_policy.evidence(row,"mail-b")
        with self.assertRaises(ValueError):email_policy.evidence({**row,"sent_or_received":"Sent"},"mail-a")

    def test_C07_inbox_bot_respects_optout_and_handover(self):
        result=bot_policy.preview(bot_policy.DEFAULT,"stop")
        self.assertTrue(result["opted_out"])
        self.assertFalse(result["dispatch_enabled"])
        self.assertTrue(bot_policy.preview(bot_policy.DEFAULT,"documents",handed_over=True)["handed_over"])

    def test_C08_call_input_requires_explicit_consent(self):
        marker="CONFIRM_APPROVED_RECIPIENT_CALL_CONSENT"
        self.assertEqual(call_input.validate("+12025550123"," Review "," ref ",marker)[1:],
                         ("Review","ref"))
        with self.assertRaises(ValueError):call_input.validate("+12025550123","Review","ref","")
        with self.assertRaises(ValueError):call_input.validate("not-number","Review","ref",marker)

    def test_C09_portal_denies_other_customer_and_member(self):
        customer={"name":"c","enabled":1}
        company={"name":"co","customer":"c","configuration":"cfg","enabled":1}
        member={"name":"m","customer":"c","company_scope":"co","member":"alice","enabled":1}
        self.assertTrue(portal_policy.member_allowed("alice",customer,company,member,True))
        self.assertFalse(portal_policy.member_allowed("bob",customer,company,member,True))
        self.assertFalse(portal_policy.member_allowed("alice",customer,{**company,"customer":"other"},member,True))

    def test_C10_automation_never_retries_unknown_or_deletes_missing(self):
        local=reconcile.Snapshot("local","1","a"*64)
        remote=reconcile.Snapshot("remote","1","a"*64)
        baseline=reconcile.Baseline(local,remote)
        self.assertEqual(reconcile.plan(local,remote,baseline,outcome_unknown=True).action,reconcile.Action.UNKNOWN)
        self.assertEqual(reconcile.plan(local,None,baseline).action,reconcile.Action.MISSING)

    def test_C11_control_center_covers_catalog_and_never_claims_live(self):
        calls=[]
        scope=module_readiness.scopes("customer","company","config","rev")
        def count(dt,filters):
            calls.append((dt,filters))
            return 0
        rows=module_readiness.rows_for(scope,{},count)
        self.assertEqual([r["code"] for r in rows],[x[0] for x in catalog.MODULES])
        self.assertTrue(all(not r["runtime_verified"] and not r["entitled"] for r in rows))
        self.assertTrue(all("configuration" in filters or "company_scope" in filters for _,filters in calls))
        missing=module_readiness.rows_for(scope,{},lambda dt,filters:None)
        self.assertTrue(all(not r["schema_ready"] for r in missing))
        for feature in entitlements.FEATURE_IDS:
            self.assertFalse(entitlements.scoped_available(feature,"a"*64,"b"*64))
