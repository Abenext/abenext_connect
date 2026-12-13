"""Regression assertions for scoped scheduler, local OCR and portal intake."""
import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class RemainingV2(unittest.TestCase):
    def source(self,path):
        source=(ROOT/(path+".py")).read_text()
        ast.parse(source)
        return source
    def test_scheduler_pages_have_stable_grants(self):
        source=self.source("sync/scheduler")
        self.assertIn('operation_id=key("online-scheduled-page-v2",job.name,kind,start)',source)
        self.assertIn("_entitled(row.integration,row.customer,row.company_scope)",source)
        self.assertIn("rows=usage.execute(",source)
    def test_oauth_exchange_fenced(self):
        source=self.source("finance/online_api")
        self.assertIn('operation_id=key("online-oauth-v2",state)',source)
        self.assertIn("invoke=exchange_and_verify",source)
    def test_portal_workers_require_current_membership_and_licence(self):
        source=self.source("intelligence/portal_intake")
        self.assertIn("row.membership,row.submitted_by,write=True",source)
        self.assertIn('action="receive",operation_id=c.rules.key("portal-receive-v2",identity)',source)
        self.assertIn("usage.execute(**args,invoke=persist)",source)
    def test_local_ocr_rechecks_before_result(self):
        source=self.source("intelligence/ocr_jobs")
        self.assertIn("if not _licensed(current):",source)
        self.assertIn("if not _licensed(doc):return",source)
        self.assertNotIn("usage.execute",source)
