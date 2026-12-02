import unittest
from pathlib import Path
import tempfile
import zipfile
from tools.check_installation import wheel

class InstallationAuditTests(unittest.TestCase):
    def test_wheel_missing_asset(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test.whl"
            with zipfile.ZipFile(path,"w") as z:z.writestr("abenext_connect/hooks.py","")
            self.assertEqual(wheel(path,["abenext_connect/hooks.py"]),[])
            self.assertEqual(wheel(path,["abenext_connect/public/logo.png"]),["Wheel missing abenext_connect/public/logo.png"])
