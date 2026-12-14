"""Defensive local policy and short-lived one-time approval receipts."""
from copy import deepcopy
import pathlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"tools"))
from mossrail_access_policy import AccessPolicy, AccessPolicyError, SCHEMA, seal_approval

PRINCIPAL = {"project":"demo-1", "actor":"agent-owner"}
REV = "a"*64
KEY = b"non-secret-constant-for-offline-tests"
NOW = 1_700_000_000


def rule(*, project="demo-1", actor="agent-owner", tools=(), directories=(), operations=()):
    return {"project":project,"actor":actor,"tools":list(tools),
            "directories":list(directories),"operations":list(operations)}


def access(*rules):
    return AccessPolicy.from_document({"schema": SCHEMA,"rules":list(rules)})


def op(kind="remove", **edit):
    row = {"op":kind,"id":"Luz","cascade":True} if kind=="remove" else {"op":kind,"id":"Luz",**edit}
    return {"path":"scenes/chapter1.json","expected_revision":REV,"operations":[row]}


class Uses:
    def __init__(self):
        self.lock = threading.Lock()
        self.seen = set()
        self.calls = 0

    def __call__(self, nonce):
        with self.lock:
            self.calls += 1
            if nonce in self.seen:
                return False
            self.seen.add(nonce)
            return True


class PolicyTest(unittest.TestCase):
    def rejects(self, policy, method, params, code, **opts):
        with self.assertRaises(AccessPolicyError) as thrown:
            policy.authorize(method, params, **{**PRINCIPAL,**opts})
        self.assertEqual(thrown.exception.code,code,thrown.exception)

    def test_closed_default_and_granular_path(self):
        policy = access(rule(tools=["scene.inspect","scene.ecs_plan"],directories=["scenes","worlds/cache"]))
        found = policy.authorize("scene.inspect",{"path":"scenes/chapters/main.json"},**PRINCIPAL)
        self.assertEqual(found,{"allowed":True,"writes":False,"destructive":False,"approval_consumed":False})
        self.rejects(access(),"scene.inspect",{"path":"scenes/chapters/main.json"},"MR_POLICY_DENIED")
        self.rejects(policy,"scene.inspect",{"path":"scenes-old/main.json"},"MR_POLICY_DENIED")
        self.rejects(policy,"scene.inspect",{"path":"scenes"},"MR_POLICY_DENIED")
        self.rejects(policy,"scene.inspect",{"path":"scenes/x.json"},"MR_POLICY_DENIED",project="demo-2")
        self.rejects(policy,"scene.inspect",{"path":"scenes/x.json"},"MR_POLICY_DENIED",actor="another-agent")
        self.rejects(policy,"scene.inspect",{"path":"../outside.json"},"MR_POLICY_PATH")
        self.rejects(policy,"scene.inspect",{"path":"scenes/.hidden.json"},"MR_POLICY_PATH")
        self.rejects(policy,"scene.inspect",{"path":"scenes\\foo.json"},"MR_POLICY_PATH")
        self.rejects(policy,"scene.inspect",{"path":"/tmp/world.json"},"MR_POLICY_PATH")
        self.rejects(policy,"task.shell",{},"MR_POLICY_TOOL")
        self.rejects(policy,"scene.query",{"path":"scenes/x.json"},"MR_POLICY_DENIED")
        self.rejects(policy,"scene.ecs_plan",{"path":"scenes/x.json","snapshot":"worlds/archive.json"},"MR_POLICY_DENIED")
        self.rejects(policy,"scene.ecs_plan",{"path":"scenes/x.json"},"MR_POLICY_ARGUMENT")
        self.assertTrue(policy.authorize("scene.ecs_plan",{"path":"scenes/x.json","snapshot":"worlds/cache/v1.json"},**PRINCIPAL)["allowed"])

    def test_cannot_combine_distinct_grants(self):
        policy = access(rule(tools=["scene.ecs_plan"],directories=["scenes"]),
                        rule(tools=["scene.ecs_plan"],directories=["snapshots"]))
        self.rejects(policy,"scene.ecs_plan",{"path":"scenes/x.json","snapshot":"snapshots/v1.json"},"MR_POLICY_DENIED")
        tool_grant = rule(tools=["scene.apply"],directories=["scenes"],operations=["add"])
        other = rule(tools=["scene.apply"],directories=["scenes"],operations=["set_local"])
        p = access(tool_grant,other)
        pairs={"path":"scenes/x.json","expected_revision":REV,"operations":[
            {"op":"add","id":"a"},{"op":"set_local","id":"b","local":{}}]}
        self.rejects(p,"scene.apply",pairs,"MR_POLICY_DENIED",write_session=True)

    def test_read_only_and_safe_edits(self):
        policy = access(rule(tools=["scene.apply"],directories=["."],operations=["set_local","remove"]))
        safe = op("set_local",local={"position":[2,5]})
        self.rejects(policy,"scene.apply",safe,"MR_POLICY_READ_ONLY")
        self.assertTrue(policy.authorize("scene.apply",safe,**PRINCIPAL,write_session=True)["writes"])
        planned = policy.authorize("scene.apply",{**op(),"dry_run":True},**PRINCIPAL,
                                   receipt={"forged":True},consume=lambda _: self.fail("consumption from dry-run"))
        self.assertEqual(planned,{"allowed":True,"writes":False,"destructive":True,"approval_consumed":False})
        self.rejects(policy,"scene.apply",op(),"MR_POLICY_APPROVAL",write_session=True)
        self.rejects(policy,"scene.apply",{**op(),"actor":"another-agent"},"MR_POLICY_ACTOR",write_session=True)
        self.rejects(policy,"scene.apply",{**op(),"dry_run":1},"MR_POLICY_ARGUMENT",write_session=True)
        self.rejects(policy,"scene.apply",{**op(),"expected_revision":"latest"},"MR_POLICY_REVISION",write_session=True)
        self.rejects(policy,"scene.apply",op("force_shell"),"MR_POLICY_OPERATION",write_session=True)

    def test_approval_exact_and_one_time_concurrent(self):
        policy = access(rule(tools=["scene.apply"],directories=["scenes"],operations=["remove"]))
        request, use = op(), Uses()
        receipt = seal_approval(KEY,**PRINCIPAL,method="scene.apply",params=request,expires_at=NOW+30,now=NOW)
        opts={"write_session":True,"receipt":receipt,"approval_key":KEY,"consume":use,"now":NOW}
        self.rejects(policy,"scene.apply",{**request,"expected_revision":"b"*64},"MR_POLICY_APPROVAL",**opts)
        self.rejects(policy,"scene.apply",{**request,"path":"scenes/other.json"},"MR_POLICY_APPROVAL",**opts)
        altered=deepcopy(request)
        altered["operations"][0]["id"]="different-node"
        self.rejects(policy,"scene.apply",altered,"MR_POLICY_APPROVAL",**opts)
        self.rejects(policy,"scene.apply",request,"MR_POLICY_APPROVAL",**{**opts,"now":NOW+30})
        self.rejects(policy,"scene.apply",request,"MR_POLICY_APPROVAL",**{**opts,"now":NOW-1})
        self.rejects(policy,"scene.apply",request,"MR_POLICY_APPROVAL",
                     **{**opts,"receipt":{**receipt,"hmac_sha256":"0"*64}})
        self.rejects(policy,"scene.apply",request,"MR_POLICY_APPROVAL",**{**opts,"approval_key":b"y"*32})
        self.rejects(policy,"scene.apply",request,"MR_POLICY_READ_ONLY",**{**opts,"write_session":False})
        self.assertEqual(use.calls,0)

        def run(_):
            try:
                return policy.authorize("scene.apply",request,**PRINCIPAL,**opts)["approval_consumed"]
            except AccessPolicyError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=4) as executor:
            results=list(executor.map(run,range(8)))
        self.assertEqual(results.count(True),1)
        self.assertEqual(results.count("MR_POLICY_APPROVAL_REPLAY"),7)
        self.assertEqual(len(use.seen),1)

    def test_receipt_bounds_and_different_destructive_kind(self):
        policy = access(rule(tools=["scene.apply","scene.revert"],directories=["scenes"],
                             operations=["set_collider2d","reparent","rename","revert"]))
        for operation, payload in (
                ("set_collider2d",{"collider":None}),("reparent",{"parent":None}),("rename",{"new_id":"New"})):
            request=op(operation,**payload)
            with self.subTest(operation=operation):
                self.rejects(policy,"scene.apply",request,"MR_POLICY_APPROVAL",write_session=True)
                with self.assertRaisesRegex(AccessPolicyError,"expiry"):
                    seal_approval(KEY,**PRINCIPAL,method="scene.apply",params=request,expires_at=NOW+301,now=NOW)
        self.assertTrue(policy.authorize("scene.apply",op("set_collider2d",collider={"box":[0,0,1,1]}),
                                         **PRINCIPAL,write_session=True)["allowed"])
        request={"path":"scenes/scene.json","expected_revision":REV,"transaction":"0"*20+"-"+"b"*16}
        receipt=seal_approval(KEY,**PRINCIPAL,method="scene.revert",params=request,expires_at=NOW+10,now=NOW)
        result=policy.authorize("scene.revert",request,**PRINCIPAL,write_session=True,receipt=receipt,
                                approval_key=KEY,consume=Uses(),now=NOW+1)
        self.assertTrue(result["approval_consumed"])

    def test_discovery_only_returns_effective_method_names(self):
        p = access(
            rule(tools=["mossrail.capabilities", "scene.inspect", "scene.apply", "scene.revert"],
                 directories=["scenes/scope-private"], operations=["add"]),
            rule(tools=["npc.plan", "scene.query"]),
            rule(project="other",tools=["scene.audit"],directories=["worlds"]),
        )
        names=p.tools_for(**PRINCIPAL)
        self.assertEqual(names,{"mossrail.capabilities","npc.plan","scene.inspect","scene.apply"})
        self.assertNotIn("scope-private",str(names))
        self.assertEqual(p.tools_for(project="other",actor=PRINCIPAL["actor"]),{"scene.audit"})
        self.assertEqual(p.tools_for(project="other",actor="unknown"),set())
        with self.assertRaises(AccessPolicyError):
            p.tools_for(project="*",actor="*")

    def test_malformed_rules_and_oversized_arguments(self):
        for bad in (rule(tools=["*"]),rule(actor="*"),rule(directories=["../segments"]),rule(operations=["shell"]),
                    rule(directories=["scenes","scenes"]),{**rule(),"unexpected":True},rule(tools=[[]])):
            with self.subTest(bad=bad),self.assertRaises(AccessPolicyError):
                access(bad)
        p=access(rule(tools=["npc.plan"],directories=[]))
        self.rejects(p,"npc.plan",{"request":{"payload":"x"*(512*1024)}},"MR_POLICY_LIMIT")
        self.rejects(p,"npc.plan",{"request":{"facts":[float("nan")]}},"MR_POLICY_ARGUMENT")


if __name__=="__main__":
    unittest.main()
