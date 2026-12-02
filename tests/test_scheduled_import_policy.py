import unittest
from abenext_connect.files.scheduled_import_policy import select

class ScheduledImportTests(unittest.TestCase):
    def test_only_new_supported_direct_files(self):
        rows=[{"id":"1","type":"File","name":"one.pdf","size":20},
              {"id":"2","type":"Folder","name":"two.pdf","size":20},
              {"id":"3","type":"File","name":"three.exe","size":20},
              {"id":"4","type":"File","name":"four.png","size":20}]
        self.assertEqual(select({"items":rows,"more":False},{"1"}),["4"])
        with self.assertRaises(ValueError):select({"items":rows,"more":True},set())
