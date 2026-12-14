"""Verify the standalone semantic document projection without touching destinations."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_semantic_docs import SemanticDocError, heading_id, parse


class SemanticDocs(unittest.TestCase):
    def test_real_versioned_guide_exact_lines_and_stable_ids(self):
        path = "docs/GUIAS-AGENTES.md"
        raw = (ROOT / path).read_bytes()
        rows, refs, diag = parse(path, raw)
        self.assertFalse(diag)
        self.assertEqual(parse(path, raw), (rows, refs, diag))
        title = next(r for r in rows.values() if r["kind"] == "document")
        head = next(r for r in rows.values() if "Primeiro jogo" in r["name"])
        child = next(r for r in rows.values() if r["name"].startswith("2.5D e 3D"))
        body = raw.decode().splitlines()
        self.assertTrue(body[head["meta"]["line"]-1].startswith("## 2. Primeiro jogo"))
        self.assertTrue(body[head["meta"]["end_line"]].startswith("## 3."))
        self.assertTrue(body[child["meta"]["line"]-1].startswith("### 2.5D"))
        self.assertLessEqual(child["meta"]["end_line"], head["meta"]["end_line"])
        self.assertEqual(child["meta"]["parent"], head["meta"]["anchor"])
        self.assertTrue(any(e["from"]==child["id"] and e.get("target")==head["id"]
                            and e["role"]=="section-parent" for e in refs))
        self.assertTrue(any(e.get("target_file")=="docs/EDITOR-SCENE-SPACE.md" for e in refs))
        with_insert = parse(path, b"\n\n"+raw)[0]
        self.assertEqual(set(rows), set(with_insert))
        self.assertEqual(with_insert[head["id"]]["meta"]["line"], head["meta"]["line"]+2)
        self.assertEqual(title["meta"]["headings"], len(rows)-1)

    def test_metadata_lexical_targets_and_range_hierarchy(self):
        raw = """---
title: Manual do projeto
project: Mossrail
purpose: Depuração autoral
tags: [Cenas, Física]
secrets: IGNORE-FRONTMATTER
---
Índice
======
## Luz e sombra
[Subseção](#luz-e-sombra)
![Clareira](../docs/evidence/scene-visual-clareira.png)
Leia `../tools/mossrail_document.py` e [API][atlas].
[Outro](FÍSICA.md#massas)
[Visit](https://site.invalid/segredo?token=UNSAFE-QUERY)
[CLi config](local%20guide.md)
### Mãos
[Missing](#não-existe)
## Luz e sombra
[Atlas]: <../schemas/asset.schema.json> "Contrato"
""".encode()
        rows, refs, diag = parse("docs/guia.md", raw)
        root = next(v for v in rows.values() if v["kind"] == "document")
        self.assertEqual(root["name"], "Manual do projeto")
        self.assertEqual(root["meta"]["project"], "Mossrail")
        self.assertEqual(root["meta"]["tags"], ["Cenas", "Física"])
        self.assertEqual(root["meta"]["external_references"], 1)
        # External URLs, inline prose and unsupported frontmatter never leak.
        output = json.dumps([rows,refs,diag], ensure_ascii=False)
        for banned in ("IGNORE-FRONTMATTER", "site.invalid", "UNSAFE-QUERY"):
            self.assertNotIn(banned, output)
        h = heading_id("docs/guia.md", "luz-e-sombra")
        self.assertIn(heading_id("docs/guia.md", "luz-e-sombra-1"), rows)
        self.assertEqual(rows[h]["meta"]["end_line"], 18)
        self.assertEqual(rows[heading_id("docs/guia.md","índice")]["meta"]["heading_end"], 9)
        by_path = {r["target_file"]: r for r in refs if "target_file" in r}
        self.assertEqual(by_path["docs/evidence/scene-visual-clareira.png"]["role"], "doc-asset")
        self.assertEqual(by_path["tools/mossrail_document.py"]["role"], "doc-code")
        self.assertEqual(by_path["schemas/asset.schema.json"]["line"], 13)
        self.assertEqual(by_path["docs/FÍSICA.md"]["target_anchor"], "massas")
        self.assertEqual(by_path["docs/local guide.md"]["role"], "doc-link")
        self.assertTrue(any(r["from"]==h and r.get("target")==h for r in refs))
        self.assertEqual([(d["code"],d["line"]) for d in diag], [("MR_DOC_ANCHOR",18)])

    def test_no_fence_or_comment_execution_and_reject_outside_links(self):
        raw = """# Visible
```sh
# Not a heading
[do not follow](hidden_asset.png)
```
<!--
# Not a heading either
-->
[bad](../../root-private.md) [user secret](../secrets.json) [external](//avoid.invalid/x)
[absolute](/docs/root.md)
`[fake](fake.jpg)`
[good](<../manual espaço.md>)
""".encode()
        rows, refs, diag = parse("docs/guia.md", raw)
        self.assertEqual([r["name"] for r in rows.values()], ["Visible", "Visible"])
        self.assertEqual([r.get("target_file") for r in refs if "target_file" in r], ["manual espaço.md"])
        self.assertEqual([d["code"] for d in diag], ["MR_DOC_REF_PATH"]*3)
        data = json.dumps([rows,refs,diag])
        for hidden in ("root-private", "avoid.invalid", "fake.jpg", "hidden_asset", "secrets.json"):
            self.assertNotIn(hidden, data)

    def test_strict_invalid_source_limits(self):
        for path,data,code in (
                ("../outside.md", b"# x", "MR_DOC_PATH"),
                ("docs/game.json", b"# x", "MR_DOC_FORMAT"),
                ("docs/file.md", b"\xff", "MR_DOC_ENCODING"),
                ("docs/file.md", b"hi\0bye", "MR_DOC_ENCODING"),
                ("docs/file.md", b"hi\n"*12001, "MR_DOC_LIMIT"),
                ("docs/file.md", b"\n".join([b"# Section"]*1025), "MR_DOC_LIMIT")):
            with self.subTest(path=path, code=code):
                with self.assertRaises(SemanticDocError) as err:
                    parse(path,data)
                self.assertEqual(err.exception.code,code)


if __name__ == "__main__":
    unittest.main()
