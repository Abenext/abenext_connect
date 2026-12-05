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
