import unittest
from urllib.parse import urlsplit,parse_qs
from abenext_connect.files import sharefile_upload as u
from abenext_connect.files import sharefile_schedule_policy as s

class UploadTests(unittest.TestCase):
    def test_no_overwrite(self):
        params=parse_qs(urlsplit(u.request_path("fo12345","Invoice.pdf",100)).query)
        self.assertEqual(params["overwrite"],["false"])
        self.assertEqual(params["method"],["standard"])
        self.assertEqual(params["fileName"],["Invoice.pdf"])
        self.assertTrue(u.preflight("Invoice.pdf",{"items":[],"more":False}))
        for listing in ({"items":[{"name":"INVOICE.pdf"}],"more":False},{"items":[],"more":True}):
            with self.assertRaises(ValueError):
                u.preflight("Invoice.pdf",listing)

    def test_specification(self):
        spec={"Method":"Standard","ChunkUri":"https://storage.example.com/upload?token=x"}
        self.assertEqual(u.specification(spec,["storage.example.com"])[1],"storage.example.com")
        for change in ({"IsDuplicateFileName":True},{"IsResume":True},{"FinishUri":"x"},{"Method":"Threaded"}):
            with self.assertRaises(ValueError):
                u.specification(dict(spec,**change),["storage.example.com"])

    def test_schedule_is_never_activation(self):
        self.assertFalse(s.normalize("Two-way","Hourly",True)["effective_enabled"])
        self.assertTrue(s.due(0,3600,60))
        self.assertFalse(s.due(0,3599,60))
        with self.assertRaises(ValueError):
            s.normalize("Two-way","Manual",True)


class ManualSyncTests(unittest.TestCase):


    def test_manual_sync_candidate_classification(self):
        from abenext_connect.files.sharefile_schedule_policy import preview_candidates
        listing={"items":[{"type":"File","id":"fi12345","name":"Bank.pdf","size":200},
            {"type":"File","id":"fi12346","name":"Invoice.xlsx","size":100},
            {"type":"File","id":"fi12347","name":"Other.exe","size":100},
            {"type":"Folder","id":"fo12345","name":"Client","size":0}],"more":False}
        originals=[{"name":"draft1","original_name":"bank.PDF","byte_count":200},
                   {"name":"draft2","original_name":"Report.pdf","byte_count":100},
                   {"name":"draft3","original_name":"Other.pdf","byte_count":100}]
        plans=[{"draft":"draft3","journal_state":"Unknown"}]
        result=preview_candidates(listing,["fi12345"],originals,plans,"Two-way")
        self.assertEqual([row["actionable"] for row in result["incoming"]],[False,True,False])
        self.assertEqual([row["actionable"] for row in result["outgoing"]],[False,True,False])
        listing["more"]=True
        self.assertFalse(any(row["actionable"] for row in preview_candidates(listing,[],originals,plans,"Export only")["outgoing"]))
        self.assertEqual(preview_candidates(listing,[],originals,plans,"Import only")["outgoing"],[])

    def test_manual_sync_scope_and_no_dispatch(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"files/sharefile_sync_api.py").read_text()
        imports=(root/"files/sharefile_import_api.py").read_text()
        script=(root/"public/connect/sharefile.js").read_text()
        body=api.split("def sync_preview(",1)[1].split("def approved_originals(",1)[0]
        self.assertIn("with probe._lock()",body)
        self.assertIn("require_manual_scope",body)
        self.assertNotIn("dispatch.execute",body)
        self.assertIn("sharefile_sync_api.require_manual_scope(configuration,manual_scope)",imports)
        self.assertIn('manual_scope:data.scope',script)
        self.assertIn('confirmation:"PREPARE_SHAREFILE_UPLOAD_ONLY"',script)


    def test_recheck_previously_imported_version_is_not_batch_candidate(self):
        listing={"items":[{"type":"File","id":"fi12345","name":"Bank.pdf","size":200},
                          {"type":"File","id":"fi12346","name":"Large.pdf","size":999999999}],"more":False}
        result=s.preview_candidates(listing,["fi12345","fi12346"],[],[],"Import only")
        self.assertEqual([row["actionable"] for row in result["incoming"]],[False,False])
        self.assertEqual([row["recheck"] for row in result["incoming"]],[True,False])

    def test_batch_import_is_bounded_confirmed_and_stops_on_failure(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        script=(root/"public/connect/sharefile.js").read_text()
        html=(root/"www/connect-sharefile.html").read_text()
        body=script.split('el("sf-sync-batch").addEventListener',1)[1].split("async function refreshSyncPreview",1)[0]
        self.assertIn("filter(row=>row.actionable).slice(0,5)",body)
        self.assertIn("window.ConnectUI.confirm",body)
        self.assertIn("await importSyncRow(data,row)",body)
        self.assertIn("syncPreview=null",body)
        self.assertNotIn("dispatch_production_upload",body)
        self.assertIn('id="sf-sync-batch"',html)
        self.assertIn("Content verified · existing document retained",script)
