import unittest
from abenext_connect.sync import dispatch
from abenext_connect.sync.operation import Operation,claim,transition

class Journal:
    def __init__(self):
        self.op=Operation("a"*64);self.durable=self.op
    def ensure(self,*a):return self.op
    def acquire(self,key,scope,version):
        self.op=claim(self.op,"b"*64,version);return self.op
    def advance(self,key,scope,lease,version,event):
        self.op=transition(self.op,lease,version,event);return self.op
    def commit(self):self.durable=self.op
    def rollback(self):self.op=self.durable

class DispatchTests(unittest.TestCase):
    def run_case(self,journal,transmit,verify):
        return dispatch.execute(journal=journal,operation="a"*64,scope=None,
            authorize=lambda:None,preflight=lambda:{"read":True},transmit=transmit,read_back=verify)
    def test_commit_before_transport(self):
        j=Journal()
        def send(evidence):
            self.assertEqual(j.durable.state,"Dispatched")
            return {"id":"1"}
        self.assertTrue(self.run_case(j,send,lambda e,a:True)["verified"])
        self.assertEqual(j.durable.state,"Succeeded")
    def test_unverified_is_unknown_not_retried(self):
        j=Journal()
        with self.assertRaises(ValueError):self.run_case(j,lambda e:{},lambda e,a:False)
        self.assertEqual(j.durable.state,"Unknown outcome")
        with self.assertRaises(ValueError):self.run_case(j,lambda e:self.fail("No retry"),lambda e,a:True)
    def test_denial_before_transport(self):
        j=Journal()
        def denied():raise PermissionError("Denied")
        with self.assertRaises(PermissionError):
            dispatch.execute(journal=j,operation="a"*64,scope=None,authorize=denied,
                preflight=lambda:self.fail("No preflight"),transmit=lambda e:self.fail("No write"),read_back=lambda e,a:True)
        self.assertEqual(j.durable.state,"Pending")

    def test_central_reservation_denial_leaves_pending(self):
        j=Journal()
        def denied(evidence):raise PermissionError("No central grant")
        with self.assertRaises(PermissionError):
            dispatch.execute(journal=j,operation="a"*64,scope=None,authorize=lambda:None,
                preflight=lambda:True,reserve=denied,transmit=lambda e:self.fail("No transport"),
                read_back=lambda e,a:self.fail("No readback"))
        self.assertEqual(j.durable.state,"Pending")
        self.assertEqual(j.op.attempt,0)
