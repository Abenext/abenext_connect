import unittest
import tempfile
import hashlib
from abenext_connect.intelligence import intake_policy as p
from abenext_connect.files import private_storage as f

class IntakeTests(unittest.TestCase):
    def test_limits(self):
        self.assertTrue(p.allowed(4,24,19))
        self.assertFalse(p.allowed(5,0,0))
        self.assertFalse(p.allowed(0,25,0))
        self.assertFalse(p.allowed(0,0,20))
    def test_fence(self):
        self.assertTrue(p.can_promote("Screening","token","token","rev","rev","digest","digest"))
        self.assertFalse(p.can_promote("Screening","token","other","rev","rev","digest","digest"))
        self.assertFalse(p.can_promote("Screening","token","token","old","rev","digest","digest"))
    def test_quarantine_separate(self):
        raw=b"sample";digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            f.store(directory,"a"*64,"b"*64,"c"*64,raw,digest,root=f.QUARANTINE_ROOT)
            with self.assertRaises(FileNotFoundError):f.read(directory,"a"*64,"b"*64,"c"*64,len(raw),digest)
            f.store(directory,"a"*64,"b"*64,"c"*64,raw,digest)
            f.clear_quarantine(directory,"a"*64,"b"*64,"c"*64,len(raw),digest)
            self.assertEqual(f.read(directory,"a"*64,"b"*64,"c"*64,len(raw),digest),raw)
