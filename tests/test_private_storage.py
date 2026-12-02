import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from abenext_connect.files import private_storage as s


@unittest.skipUnless(hasattr(os,"O_NOFOLLOW"),"Linux private storage required")
class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.customer="a"*64
        self.company="b"*64
        self.draft="c"*64
        self.data=b"%PDF-1.7\nsample"
        self.digest=hashlib.sha256(self.data).hexdigest()

    def store(self,data=None):
        value=self.data if data is None else data
        with patch.object(s,"MIN_FREE_BYTES",0):
            s.store(self.temp.name,self.customer,self.company,self.draft,value,hashlib.sha256(value).hexdigest())

    def test_roundtrip_and_no_overwrite(self):
        self.store();self.store()
        self.assertEqual(s.read(self.temp.name,self.customer,self.company,self.draft,len(self.data),self.digest),self.data)
        with self.assertRaises(ValueError):
            self.store(b"changed")
        path=Path(self.temp.name)/s.ROOT/self.customer/self.company/(self.draft+".bin")
        self.assertEqual(path.read_bytes(),self.data)
        self.assertEqual(path.stat().st_mode&0o777,0o600)

    def test_wrong_scope(self):
        self.store()
        with self.assertRaises(OSError):
            s.read(self.temp.name,"d"*64,self.company,self.draft,len(self.data),self.digest)

    def test_symlink(self):
        root=Path(self.temp.name)/s.ROOT
        root.symlink_to("/tmp",target_is_directory=True)
        with self.assertRaises(OSError):
            self.store()

    def test_quota(self):
        s.check_quota(0,0,100,1,1)
        for args in ((1,0,100,1,1),(0,1048576,1,2,1),(0,0,1,True,1)):
            with self.assertRaises(ValueError):
                s.check_quota(*args)
