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
