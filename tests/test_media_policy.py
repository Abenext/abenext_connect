import unittest
import hashlib
import json
import base64
from abenext_connect.communications import media_policy as p

class MediaPolicyTests(unittest.TestCase):
    def test_signed_descriptor_and_download(self):
        raw=b"%PDF-test";h=hashlib.sha256(raw).hexdigest()
        receipt=p.reference({"id":"wamid.A","from":"923001234567","type":"document","document":{
            "id":"123456","mime_type":"application/pdf","sha256":base64.b64encode(bytes.fromhex(h)).decode()}})
        remote={"id":"123456","messaging_product":"whatsapp","mime_type":"application/pdf",
            "sha256":h,"file_size":len(raw),"url":"https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=123456"}
        def fake(url,token,limit):
            if url.startswith("https://graph.facebook.com/"):
                self.assertIn("phone_number_id=654321",url)
                return json.dumps(remote).encode(),"application/json"
            return raw,"application/pdf"
        self.assertEqual(p.download(receipt,"654321","v24.0","test",getter=fake)[3],h)
        remote["url"]="https://example.test/media"
        with self.assertRaises(ValueError):p.download(receipt,"654321","v24.0","test",getter=fake)
    def test_unsupported(self):
        self.assertIsNone(p.reference({"type":"audio"}))
        with self.assertRaises(ValueError):p.digest("invalid")
