"""Check the published shapes and graph invariants without filesystem side effects."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_production_model import CAPACITY, ProductionError, SCHEMA, schema_document, validate


def task(identifier, *, status="todo", depends_on=(), tests=(), assets=(), scenes=()):
    return {"id": identifier, "title": "Revisar a Clareira", "milestone": "m1", "status": status,
            "depends_on": list(depends_on), "requirements": [66, 70], "files": ["core/scene.cpp"],
            "commits": ["0123456789abcdef" * 2 + "01234567"], "tests": list(tests),
            "assets": list(assets), "scenes": list(scenes)}


def plan():
    return {
        "schema": SCHEMA, "project": "ronda-neon",
        "roadmap": [{"id": "road1", "title": "Primeiro capítulo", "milestones": ["m1"]}],
        "milestones": [{"id": "m1", "title": "Vertical slice", "target": "2028-02-29"}],
        "tasks": [
            task("t1", status="done", tests=("check1",), assets=("asset1",), scenes=("scene1",)),
            task("t2", status="doing", depends_on=("t1",)),
            task("t3", status="blocked", depends_on=("t2",), tests=("check2",)),
        ],
        "records": [
            {"id": "decision1", "kind": "decision", "task": "t1", "title": "Entradas por tick", "status": "accepted",
             "detail": "Roda o mesmo script.\n\tPortável", "severity": None},
            {"id": "risk1", "kind": "risk", "task": None, "title": "Risco geral", "status": "open",
             "detail": "Precisa de teste em outro computador.", "severity": "medium"},
        ],
        "tests": [
            {"id": "check1", "path": "evidence/replay.json", "status": "pass", "sha256": "f" * 64},
            {"id": "check2", "path": "evidence/mobile.json", "status": "fail", "sha256": "1" * 64},
        ],
        "assets": [{"id": "asset1", "path": "assets/letreiro.png", "status": "pass", "sha256": "2" * 64}],
        "scenes": [{"id": "scene1", "path": "scenes/cena.json", "status": "pass", "sha256": "3" * 64}],
        "regressions": [{"id": "reg1", "task": "t3", "test": "check2", "title": "Câmera deslocada", "status": "open"}],
    }


class ModelTest(unittest.TestCase):
    def rejects(self, adjust, code):
        data = plan()
        adjust(data)
        birth = deepcopy(data)
        with self.assertRaises(ProductionError) as error:
            validate(data)
        self.assertEqual(error.exception.code, code, error.exception)
        self.assertEqual(data, birth, "a failed validation must not mutate the caller's plan")

    def test_schema_current(self):
        published = json.loads((ROOT / "schemas/production.schema.json").read_text())
        self.assertEqual(published, schema_document())
        self.assertEqual(published["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertFalse(published["additionalProperties"])
        self.assertEqual(set(published["required"]), set(plan()))
        self.assertEqual(published["$defs"]["tasks"]["properties"]["depends_on"]["maxItems"], 128)

    def test_valid_unchanged(self):
        data = plan()
        birth = deepcopy(data)
        self.assertIs(validate(data), data)
        self.assertEqual(birth, data)
        empty = {key: [] if isinstance(value, list) else value for key, value in data.items()}
        self.assertIs(validate(empty), empty)
        data["milestones"][0]["target"] = None
        data["roadmap"].append({"id": "road2", "title": "Segunda trilha", "milestones": ["m1"]})
        data["records"].append({"id": "cont1", "kind": "issue", "task": "t2", "title": "Desacordo",
                                "status": "resolved", "detail": "Fechado.", "severity": "low"})
        validate(data)

    def test_types_dates_fields_enums_and_hashes(self):
        for adjust, code in (
            (lambda p: p.update(schema="mossrail.production/v2"), "MR_PROD_VERSION"),
            (lambda p: p.update(not_mine=""), "MR_PROD_SCHEMA"),
            (lambda p: p.update(tasks={}), "MR_PROD_SCHEMA"),
            (lambda p: p["records"][0].pop("detail"), "MR_PROD_SCHEMA"),
            (lambda p: p["milestones"][0].update(target="2027-02-29"), "MR_PROD_SCHEMA"),
            (lambda p: p["milestones"][0].update(target="0000-01-01"), "MR_PROD_SCHEMA"),
            (lambda p: p["tasks"][0].update(requirements=[True]), "MR_PROD_SCHEMA"),
            (lambda p: p["tasks"][0].update(requirements=[76]), "MR_PROD_SCHEMA"),
            (lambda p: p["tasks"][0].update(commit=["abc"]), "MR_PROD_SCHEMA"),
            (lambda p: p["tasks"][0].update(commits=["a" * 39]), "MR_PROD_SCHEMA"),
            (lambda p: p["tasks"][0].update(status="closed"), "MR_PROD_SCHEMA"),
            (lambda p: p["tasks"][0].update(title="Linha\nextra"), "MR_PROD_SCHEMA"),
            (lambda p: p["records"][0].update(detail="   "), "MR_PROD_SCHEMA"),
            (lambda p: p["records"][0].update(detail="\ud800"), "MR_PROD_SCHEMA"),
            (lambda p: p["assets"][0].update(status="ok"), "MR_PROD_SCHEMA"),
            (lambda p: p["assets"][0].update(sha256="F" * 64), "MR_PROD_SCHEMA"),
            (lambda p: p["assets"][0].update(sha256=None), "MR_PROD_EVIDENCE"),
        ):
            with self.subTest(code=code, mutation=adjust.__code__.co_firstlineno):
                self.rejects(adjust, code)

    def test_dependencies_duplicates_and_progress(self):
        for adjust, code in (
            (lambda p: p["roadmap"][0].update(milestones=["missing"]), "MR_PROD_REFERENCE"),
            (lambda p: p["roadmap"][0].update(milestones=[]), "MR_PROD_REFERENCE"),
            (lambda p: p["tasks"][0].update(milestone="t2"), "MR_PROD_REFERENCE"),
            (lambda p: p["tasks"][1].update(depends_on=["missing"]), "MR_PROD_REFERENCE"),
            (lambda p: p["tasks"][0].update(tests=["asset1"]), "MR_PROD_REFERENCE"),
            (lambda p: p["records"][0].update(task="scene1"), "MR_PROD_REFERENCE"),
            (lambda p: p["regressions"][0].update(task="t2"), "MR_PROD_REFERENCE"),
            (lambda p: p["regressions"][0].update(test="asset1"), "MR_PROD_REFERENCE"),
            (lambda p: p["tasks"][0].update(id="asset1"), "MR_PROD_DUPLICATE"),
            (lambda p: p["tasks"][1].update(depends_on=["t1", "t1"]), "MR_PROD_DUPLICATE"),
            (lambda p: p["tasks"][0].update(depends_on=["t1"]), "MR_PROD_CYCLE"),
            (lambda p: p["tasks"][0].update(depends_on=["t3"]), "MR_PROD_CYCLE"),
            (lambda p: p["tasks"][0].update(status="todo"), "MR_PROD_PROGRESS"),
            (lambda p: p["tasks"][1].update(status="done", depends_on=["t3"]), "MR_PROD_CYCLE"),
            (lambda p: p["scenes"][0].update(status="review"), "MR_PROD_PROGRESS"),
            (lambda p: p["regressions"][0].update(task="t1", test="check1"), "MR_PROD_PROGRESS"),
        ):
            with self.subTest(code=code, mutation=adjust.__code__.co_firstlineno):
                self.rejects(adjust, code)

    def test_bounded_safe_paths(self):
        for path in ("../scene.json", "/etc/passwd", "assets//file", "assets/.hidden/file",
                     "assets/secret.pem", "my\\desktop", "asset\x00.txt", "assets/secrets.json",
                     "assets/cafe\u0301.png", "X:/test.png"):
            with self.subTest(path=path):
                self.rejects(lambda p: p["assets"][0].update(path=path), "MR_PROD_PATH")
        self.rejects(lambda p: p["tasks"][0].update(files=["x"] * 129), "MR_PROD_LIMIT")
        self.rejects(lambda p: p.update(roadmap=[p["roadmap"][0]] * (CAPACITY["roadmap"] + 1)), "MR_PROD_LIMIT")

    def test_iterative_dag(self):
        data = plan()
        data["regressions"] = []
        data["records"] = []
        data["tasks"] = [task(f"step{index}", depends_on=(f"step{index-1}",) if index else ())
                         for index in range(1500)]
        # Reverse order prevents order-of-file assumptions.
        data["tasks"].reverse()
        validate(data)
        data["tasks"][-1]["depends_on"] = ["step1499"]
        with self.assertRaises(ProductionError) as error:
            validate(data)
        self.assertEqual(error.exception.code, "MR_PROD_CYCLE")


if __name__ == "__main__":
    unittest.main()
