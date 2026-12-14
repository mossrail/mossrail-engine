#!/usr/bin/env python3
"""Validate bounded lexical C/C++ symbols and agent relations on actual engine source."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_semantic_code import SemanticCodeError, index_sources, link_projections, parse_source  # noqa: E402


class SemanticCodeTest(unittest.TestCase):
    def test_real_engine_source_names_lines_relationships(self):
        files = ["core/scene.hpp","core/scene.cpp","core/types.hpp","graphics/graphics.hpp","graphics/renderer.cpp"]
        data = {p:(ROOT/p).read_bytes() for p in files}
        result = index_sources(data)
        symbols = {s["qualified"]:s for s in result["symbols"]}
        for qualified, path in (("pixel::Scene::step","core/scene.cpp"),("pixel::Sprite","core/types.hpp"),
                                ("pixel::drawTile","graphics/renderer.cpp")):
            s = symbols[qualified]
            self.assertEqual(s["file"],path)
            self.assertIn(s["name"],data[path].decode().splitlines()[s["line"]-1])
        self.assertTrue(any(x["file"]=="core/scene.hpp" for x in symbols["pixel::Scene::step"]["locations"]))
        wanted = ("pixel::Scene::step","pixel::Scene::controls")
        self.assertTrue(any(x["kind"]=="call" and x["source"]==symbols[wanted[0]]["id"] and
                            x["target"]==symbols[wanted[1]]["id"] and x["resolution"]=="resolved"
                            and "controls(" in data[x["file"]].decode().splitlines()[x["line"]-1]
                            for x in result["relations"]))
        self.assertTrue(any(x["kind"]=="include" and x["source"]=="file:core/scene.cpp" and
                            x["target"]=="file:core/scene.hpp" for x in result["relations"]))
        self.assertGreater(result["counts"]["symbols"],40)
        self.assertGreater(result["counts"]["relations"],40)

    def test_incremental_projection_pure_invariant_and_stable_symbol_ids(self):
        header = """
namespace studio {
struct Base {};
struct Item : Base {};
int inspect(Item const &arg);
int inspect(int raw);
}
"""
        source = """#include "kit.hpp"
/* void made_up() {} */
namespace studio {
int inspect(Item const &item) {
  auto txt = R"(void fake() {})";
  return inspect(5);
}
int inspect(int x) { return 0; }
}"""
        files = {"kit.hpp":header, "feature.cpp":source}
        first = {k:parse_source(k,v) for k,v in files.items()}
        wire = json.loads(json.dumps(first))
        unmodified = copy.deepcopy(wire)
        linked = link_projections(wire)
        self.assertEqual(wire,unmodified)
        self.assertEqual(linked,index_sources(files))
        self.assertNotIn("fake",{s["name"] for s in linked["symbols"]})
        self.assertNotIn("made_up",{s["name"] for s in linked["symbols"]})
        self.assertTrue(any(x["kind"]=="inherits" and x["resolution"]=="resolved" for x in linked["relations"]))
        self.assertTrue(any(x["kind"]=="use" and x["name"]=="Item" and x["resolution"]=="resolved"
                            for x in linked["relations"]))
        ambiguous = next(x for x in linked["relations"] if x["kind"]=="call" and x["name"]=="inspect")
        self.assertEqual(ambiguous["resolution"],"ambiguous") # same arity; no Type AST inference
        self.assertEqual(len(ambiguous["candidates"]),2)
        modified = {**first,"feature.cpp":parse_source("feature.cpp","\n\n"+source)}
        next_run = link_projections(modified)
        self.assertEqual({s["id"] for s in next_run["symbols"]},{s["id"] for s in linked["symbols"]})
        self.assertNotEqual(next_run["relations"],linked["relations"])

    def test_c_sources_diagnostics_paths_and_budgets(self):
        data = {"unit.c":b'#if FLAG\nint answer(void){return 42;}\n#endif\n/* unfinished',
                "bad.cpp":b"\xff", "text.hpp":"inline;\nnamespace v1 {\nstruct Broken {\n"}
        result = index_sources(data)
        self.assertTrue(any(s["name"]=="answer" for s in result["symbols"]))
        self.assertTrue({"MR_CODE_CONDITIONAL","MR_CODE_COMMENT","MR_CODE_UTF8","MR_CODE_DELIMITER"}<=
                        {x["code"] for x in result["diagnostics"]})
        with self.assertRaisesRegex(SemanticCodeError,"relative"):
            parse_source("../escape.cpp","int value() {return 0;}")
        with self.assertRaisesRegex(SemanticCodeError,"512 KiB"):
            parse_source("huge.cpp"," "*(512*1024+1))
        with self.assertRaisesRegex(SemanticCodeError,"256"):
            index_sources({f"f{i}.cpp":"" for i in range(257)})


if __name__=="__main__":
    unittest.main()
