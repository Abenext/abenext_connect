import json
import unittest
from abenext_connect.finance import online_write
from abenext_connect.files import sharefile_write

class WriteTransportTests(unittest.TestCase):
    def test_wire_numeric_precision(self):
        candidate={"entity":"Invoice","body":{"Line":[{"Amount":"12.50","SalesItemLineDetail":{"Qty":"1","UnitPrice":"12.50"}}]}}
        result=json.loads(online_write.wire(candidate))
        self.assertEqual(result["Line"][0]["Amount"],12.5)
        candidate["body"]["Line"][0]["Amount"]="1.0000000000000000001"
        with self.assertRaises(ValueError):online_write.wire(candidate)
    def test_production_blocked_before_network(self):
        with self.assertRaises(ValueError):online_write.create("Production","123","secret",{}, "a"*64)
