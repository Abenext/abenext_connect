"""Source-level regression checks, not live ShareFile integration tests."""
import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class ShareFileV2(unittest.TestCase):
    def source(self,name):
        text=(ROOT/"files"/(name+".py")).read_text()
        ast.parse(text)
        return text

    def test_scope_and_grant(self):
        source=self.source("sharefile_licensing")
        self.assertIn("guard.require_scope(FEATURE,owner.name,company.name)",source)
        self.assertLess(source.index("usage.reserve(**args)"),source.index("usage.begin(name,**args)"))
        self.assertLess(source.index("usage.begin(name,**args)"),source.index("yield"))
        self.assertIn('usage.finish(name,"unknown",0)',source)

    def test_network_paths(self):
        api=self.source("sharefile_api")
        for purpose in ("oauth-exchange","folder-mapping-list","folder-mapping-verify","folder-preview","file-download"):
            self.assertIn('licensing.operation(doc,"'+purpose+'"',api)
        self.assertIn('licensing.operation(doc,"file-import"',self.source("sharefile_import_api"))
        sync=self.source("sharefile_sync_api")
        self.assertIn("operation_id=operation",sync)
        self.assertIn('licensing.operation(connection,"upload"',sync)
        self.assertIn('licensing.operation(connection,"upload-preflight"',sync)
        self.assertIn("dispatch.execute(",sync)
        self.assertIn("sharefile_write.read_back(",sync)

    def test_scheduled_ids(self):
        source=self.source("scheduled_import")
        self.assertIn('key("sharefile-scheduled-list-v2",run_name)',source)
        self.assertIn('key("sharefile-scheduled-file-v2",run_name,identity)',source)
        self.assertIn("scheduled=True",source)

    def test_rpc_functions_remain_module_level(self):
        tree=ast.parse(self.source("sharefile_sync_api"))
        names={node.name for node in tree.body if isinstance(node,ast.FunctionDef)}
        self.assertTrue({"sync_preview","approved_originals","prepare_upload","upload_history","dispatch_production_upload"} <= names)

    def test_actual_transfer_rechecks_grant_after_ticket_preparation(self):
        write=self.source("sharefile_write")
        self.assertLess(write.index('spec=sf.request_json'),write.index('before_transmit()'))
        self.assertLess(write.index('before_transmit()'),write.index('return upload.transmit'))
        sync=self.source("sharefile_sync_api")
        self.assertIn("before_transmit=before_transmit",sync)
        self.assertIn("verify_grant()",sync)
        usage=(ROOT/"licensing_v2/usage.py").read_text()
        ast.parse(usage)
        check=usage.split("def verify_started(",1)[1].split("def _submit_settlement(",1)[0]
        self.assertIn('record.state!="Started"',check)
        self.assertIn("_verify(doc,op,json.loads(record.grant_json))",check)
        self.assertNotIn('service.signed("grant"',check)
