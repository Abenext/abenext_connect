import unittest
import base64
import hmac
import hashlib
from urllib.parse import urlencode
from abenext_connect.files import sharefile_protocol as s

class ShareFileProtocolTests(unittest.TestCase):
    def test_origin(self):
        self.assertEqual(s.origin("example","sharefile.com"),"https://example.sharefile.com")
        for account,plane in (("evil.com","sharefile.com"),("x","evil.com"),("a@b","sf-api.com")):
            with self.assertRaises(ValueError):s.origin(account,plane)

    def test_callback(self):
        raw=urlencode({"code":"abc+1","state":"a"*64,"subdomain":"example","apicp":"sharefile.com","appcp":"sharefile.com"})
        mac=base64.b64encode(hmac.new(b"secret",(s.CALLBACK+"?"+raw).encode(),hashlib.sha256).digest()).decode()
        signed=raw+"&"+urlencode({"h":mac})
        self.assertEqual(s.signed_callback(s.CALLBACK,signed.encode(),"secret")["code"],"abc+1")
        with self.assertRaises(ValueError):s.signed_callback(s.CALLBACK,signed.replace("example","other").encode(),"secret")
        with self.assertRaises(ValueError):s.signed_callback(s.CALLBACK,(signed+"&state=x").encode(),"secret")

    def test_tokens(self):
        value={"access_token":"a","refresh_token":"b","token_type":"Bearer","subdomain":"example","apicp":"sharefile.com","appcp":"sharefile.com","expires_in":3600}
        self.assertEqual(s.tokens(value,"example","sharefile.com"),("a","b",3600))
        with self.assertRaises(ValueError):s.tokens(value,"other","sharefile.com")

    def test_folder(self):
        row={"Id":"fo12345","Name":"Client","odata.metadata":"https://example.sf-api.com/sf/v3/$metadata#Items/ShareFile.Api.Models.Folder@Element"}
        self.assertEqual(s.folder(row,"fo12345")["name"],"Client")
        with self.assertRaises(ValueError):s.folder(row,"fo12346")
        self.assertTrue(s.children({"value":[row],"odata.nextLink":"untrusted"})["more"])

    def test_children_explorer_metadata(self):
        row={"Id":"fo12345","Name":"Accounts","odata.type":"ShareFile.Api.Models.Folder",
             "FileSizeBytes":23*1024*1024,"ProgenyEditDate":"2026-11-23T12:00:00Z",
             "CreatorFirstName":"Test","CreatorLastName":"User","LastActivityUserNameShort":"T. User"}
        item=s.children({"value":[row]})["items"][0]
        self.assertEqual(item["size"],23*1024*1024)
        self.assertEqual(item["creator"],"Test User")
        self.assertEqual(item["last_modified"],row["ProgenyEditDate"])
        self.assertEqual(item["modified_by"],"T. User")
        missing=s.children({"value":[{"Id":"fo12346","Name":"Empty"}]})["items"][0]
        self.assertIsNone(missing["size"])
        self.assertEqual(missing["creator"],"")


    def test_saved_secret_suffix_never_returns_full_secret(self):
        self.assertEqual(s.secret_suffix("sample-secret-ABC123"),"ABC123")
        for value in (None,"","123456","123",False):
            self.assertEqual(s.secret_suffix(value),"")
        self.assertEqual(s.secret_suffix("1234567"),"234567")

    def test_secret_hint_does_not_replace_password_input(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"files/sharefile_api.py").read_text()
        js=(root/"public/connect/sharefile.js").read_text()
        html=(root/"www/connect-sharefile.html").read_text()
        self.assertIn('"secret_suffix":sf.secret_suffix(secret)',api)
        self.assertIn('el("sf-secret").value="";',js)
        self.assertIn('el("sf-secret").placeholder=data.has_secret?',js)
        self.assertIn('!el("sf-secret").value',js)
        self.assertIn('id="sf-secret" type="password"',html)


    def test_mapping_picker_only_returns_folders(self):
        rows=[{"Id":"fo12345","Name":"Customer A","odata.type":"ShareFile.Api.Models.Folder"},
              {"Id":"fi12345","Name":"Private.pdf","odata.type":"ShareFile.Api.Models.File"},
              {"Id":"co12345","Name":"Connector","odata.type":"ShareFile.Api.Models.Connector"}]
        result=s.mapping_folders({"value":rows,"odata.nextLink":"untrusted"})
        self.assertEqual(result,{"folders":[{"id":"fo12345","name":"Customer A"}],"more":True})

    def test_mapping_path_is_bounded_and_no_cycles(self):
        self.assertEqual(s.mapping_path(None),[])
        self.assertEqual(s.mapping_path(["fo12345","fo12346"]),["fo12345","fo12346"])
        for value in ("fo12345",["fo12345","fo12345"],["../escape"],["fo1234"+str(i) for i in range(7)]):
            with self.assertRaises(ValueError):
                s.mapping_path(value)

    def test_folder_picker_keeps_mapping_explicit(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"files/sharefile_api.py").read_text()
        js=(root/"public/connect/sharefile.js").read_text()
        html=(root/"www/connect-sharefile.html").read_text()
        body=api.split("def mapping_folders(",1)[1].split("def map_folder(",1)[0]
        self.assertIn("probe._admin()",body)
        self.assertIn('origin+"/sf/v3/Items?$top=100"',body)
        self.assertIn('metadata.get("Id")!=parent',body)
        self.assertNotIn("doc.save(",body)
        self.assertIn("Verify and assign this exact ShareFile folder to ",js)
        self.assertIn('id="sf-folder-picker"',html)
