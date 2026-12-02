import copy
import json
import unittest
from pathlib import Path
from abenext_connect.communications import bot_policy as b,policy as p

class WhatsAppBotTests(unittest.TestCase):
    def test_provider_options(self):
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        schema=json.loads((root/"abenext_connect/doctype/abenext_connect_channel/abenext_connect_channel.json").read_text())
        self.assertEqual(set(next(x for x in schema["fields"] if x["fieldname"]=="provider")["options"].splitlines()),set(p.PROVIDERS))
        for provider in p.PLANNED_PROVIDERS:
            self.assertEqual(p.channel(provider,"+923001234567")["identity"],"+923001234567")
            self.assertIn("pending",p.provider_status(provider))
    def test_menu(self):
        self.assertEqual(b.preview(b.DEFAULT,"hi")["action"],"Menu")
        self.assertEqual(b.preview(b.DEFAULT,"1")["action"],"Portal guidance")
        self.assertTrue(b.preview(b.DEFAULT,"2")["handed_over"])
        self.assertEqual(b.preview(b.DEFAULT,"unknown")["action"],"Fallback")
    def test_suppression(self):
        self.assertTrue(b.preview(b.DEFAULT,"STOP")["opted_out"])
        self.assertEqual(b.preview(b.DEFAULT,"hi",True)["reply"],"")
        self.assertEqual(b.preview(b.DEFAULT,"menu",False,True)["reply"],"")
        self.assertFalse(b.preview(b.DEFAULT,"hi")["dispatch_enabled"])
    def test_reserved_keyword(self):
        settings=copy.deepcopy(b.DEFAULT)
        settings["rules"][0]["keyword"]="stop"
        with self.assertRaises(ValueError):b.normalize(settings)
