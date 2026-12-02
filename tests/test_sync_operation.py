import unittest
from abenext_connect.sync.operation import Operation, claim, transition


class OperationTests(unittest.TestCase):
    def test_success(self):
        op = claim(Operation("a"*64), "b"*32, 0)
        op = transition(op, op.lease, op.version, "dispatch")
        op = transition(op, op.lease, op.version, "acknowledge")
        self.assertEqual(op.state, "Succeeded")
        with self.assertRaises(ValueError):
            claim(op, "c"*32, op.version)

    def test_timeout_cannot_be_retried_blindly(self):
        op = claim(Operation("a"*64), "b"*32, 0)
        op = transition(op, op.lease, op.version, "dispatch")
        op = transition(op, op.lease, op.version, "timeout")
        with self.assertRaises(ValueError):
            claim(op, "c"*32, op.version)
        op = transition(op, op.lease, op.version, "verified_not_applied")
        self.assertEqual(claim(op, "c"*32, op.version).attempt, 2)

    def test_stale_claim(self):
        op = claim(Operation("a"*64), "b"*32, 0)
        with self.assertRaises(ValueError):
            transition(op, "c"*32, op.version, "dispatch")
        with self.assertRaises(ValueError):
            transition(op, op.lease, 0, "dispatch")
