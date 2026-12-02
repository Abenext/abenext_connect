import unittest
from abenext_connect.login_policy import target,TARGETS

class LoginPolicyTests(unittest.TestCase):
    def test_targets(self):
        for path in TARGETS:self.assertEqual(target(path),path)
    def test_no_open_redirect(self):
        for path in (None,1,"https://example.com","//example.com","/connect?x=y","/login"):
            self.assertEqual(target(path),"/connect")
