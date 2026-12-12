"""Every whitelisted Connect route must be explicitly classified."""
import ast
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class EndpointInventory(unittest.TestCase):
    def test_every_rpc_classified(self):
        tree=ast.parse((ROOT/"licensing_v2/guard.py").read_text())
        tree.body=[n for n in tree.body if not isinstance(n,ast.ImportFrom)]
        env={}
        exec(compile(tree,"<guard>","exec"),env)
        known=set(env["READS"])|set(env["WRITES"])|env["LICENCE_RPC"]|env["DESKTOP_CANCEL"]|env["WHATSAPP_CALLBACKS"]|{
            env["DESKTOP_SOAP"],env["ONLINE_CALLBACK"],env["SHAREFILE_CALLBACK"],
            "abenext_connect.finance.desktop_write_session.soap"}
        actual=set()
        for path in ROOT.rglob("*.py"):
            module="abenext_connect."+".".join(path.relative_to(ROOT).with_suffix("").parts)
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                for decorator in node.decorator_list:
                    target=decorator.func if isinstance(decorator,ast.Call) else decorator
                    if isinstance(target,ast.Attribute) and target.attr=="whitelist":
                        actual.add(module+"."+node.name)
        self.assertFalse(actual-known,"Unclassified Connect RPCs: "+", ".join(sorted(actual-known)))
