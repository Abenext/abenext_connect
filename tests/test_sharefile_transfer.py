import unittest
from abenext_connect.files import sharefile_transfer as t

class TransferTests(unittest.TestCase):
    def test_storage_allowlist(self):
        self.assertEqual(t.allowed_storage("https://storage.example.com/path?token=abc",["storage.example.com"]),"storage.example.com")
        for url in ("http://storage.example.com/x","https://storage.example.com.evil.net/x","https://user@storage.example.com/x","https://storage.example.com:8443/x","https://127.0.0.1/x"):
            with self.assertRaises(ValueError):
                t.allowed_storage(url,["storage.example.com","127.0.0.1"])

    def test_metadata(self):
        obj={"Id":"fi12345","StreamID":"st12345","FileName":"Invoice.pdf","FileSizeBytes":123,
             "odata.type":"ShareFile.Api.Models.File"}
        self.assertEqual(t.file_metadata(obj,"fi12345")["filename"],"Invoice.pdf")
        for change in ({"FileName":"../Invoice.pdf"},{"FileSizeBytes":10**9},{"odata.type":"ShareFile.Api.Models.Folder"},{"Id":"fi12346"},{"IsQuarantined":True}):
            with self.assertRaises(ValueError):
                t.file_metadata(dict(obj,**change),"fi12345")

    def test_browser_download_metadata_does_not_relax_import(self):
        # Excel and CSV are intentionally supported by the screened document
        # import pipeline. A download-only Office format remains disallowed.
        obj={"Id":"fi12345","StreamID":"st12345","FileName":"Report.docx","FileSizeBytes":123,
             "odata.type":"ShareFile.Api.Models.File"}
        with self.assertRaises(ValueError):
            t.file_metadata(obj,"fi12345")
        self.assertEqual(t.file_metadata(obj,"fi12345",allow_other_types=True)["filename"],"Report.docx")
        for change in ({"FileSizeBytes":10**9},{"IsQuarantined":True},{"FileName":"../Report.docx"}):
            with self.assertRaises(ValueError):
                t.file_metadata(dict(obj,**change),"fi12345",allow_other_types=True)

    def test_screened_spreadsheet_import_metadata(self):
        obj={"Id":"fi12345","StreamID":"st12345","FileSizeBytes":123,
             "odata.type":"ShareFile.Api.Models.File"}
        for filename in ("Report.xlsx","Report.xls","Report.csv","Report.XLSX"):
            item=dict(obj,FileName=filename)
            self.assertEqual(t.file_metadata(item,"fi12345")["filename"],filename)
            for change in ({"FileSizeBytes":10**9},{"IsQuarantined":True},{"IsHidden":True}):
                with self.assertRaises(ValueError):
                    t.file_metadata(dict(item,**change),"fi12345")
        for filename in ("Report.xlsm","Report.exe","Report.docx","../Report.xlsx"):
            with self.assertRaises(ValueError):
                t.file_metadata(dict(obj,FileName=filename),"fi12345")

    def test_preserve_versions(self):
        self.assertEqual(t.relation(None,"a","v1"),"Imported new file")
        self.assertEqual(t.relation({"id":"v1","digest":"a"},"b","v2"),"New remote version; retained prior copy")
        self.assertEqual(t.relation({"id":"v1","digest":"a"},"b","v1"),"Version identity conflict")


    def test_import_subfolder_scope_and_ocr_guards(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"files/sharefile_import_api.py").read_text()
        script=(root/"public/connect/sharefile.js").read_text()
        self.assertIn("folder,trail=api._browse_scope(doc,folder_path,bearer,origin)",api)
        self.assertIn("api._browse_scope(doc,folder_path,bearer,origin)!=(folder,trail)",api)
        self.assertIn('key=fingerprint(scope,identity)',api)
        self.assertIn('drafts.persist_original(cfg,filename,mime,raw,digest)',api)
        self.assertIn('if created and frappe.conf.get("abenext_connect_ocr_worker_enabled") is True and frappe.conf.get("abenext_connect_full_ocr_verified") is True:',api)
        self.assertIn('confirmation:"AUTHORIZED_SHAREFILE_IMPORT"',script)
        self.assertIn('folder_path:folderPath.slice()',script)
        self.assertIn('Import to Documents',script)


    def test_import_history_and_document_navigation_preserve_scope(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"files/sharefile_import_api.py").read_text()
        share=(root/"public/connect/sharefile.js").read_text()
        docs=(root/"public/connect/document-review.js").read_text()
        self.assertIn("original.content_digest==row.content_digest",api)
        self.assertIn("not original.library_recycled_at",api)
        self.assertIn('row.review_status==="Approved for review"',share)
        self.assertIn('doc.configuration!==configuration',docs)
        self.assertIn('rpc("open_document",{name:target})',docs)
        self.assertIn('bar.removeAttribute("value")',share)
        self.assertIn('withTransfer("Uploading "+row.filename',share)
