#!/usr/bin/env python3
"""Add the tested graph extension to a verified portable WebAssembly build."""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mossrail_visual_script import Graph, GraphError, read_json  # noqa: E402

WASM = re.compile(rb'<script id="oficina-wasm" type="application/octet-stream">([a-zA-Z0-9+/=]+)</script>')
BOOT = """;(()=>{
const spec = @GRAPH@;
globalThis.MossrailPortableExtensions = [
 ...(Array.isArray(globalThis.MossrailPortableExtensions) ? globalThis.MossrailPortableExtensions : []),
 {id:'visual-script',connect:()=>MossrailPortableVisualScript.connect(spec,{present(snapshot){
   const el=document.querySelector('#portable-visual-script-status');
   const {state}=snapshot;
   el.textContent=state.completed?'Objetivo da ronda concluído.'
     :state.briefed?'Orientação recebida. Encontre a saída.'
     :'Fale com o guardião antes de ir à saída.';
   el.dataset.phase=state.completed?'complete':state.briefed?'briefed':'waiting';
 }})}
];
})();"""


def verified_wasm(base_dir):
    identity = read_json(base_dir / "IDENTIDADE.json")
    with (base_dir / "index.html").open("rb") as handle:
        content = handle.read(12*1024*1024 + 1)
    if len(content) > 12*1024*1024:
        raise ValueError("Portable index exceeds 12 MiB")
    if hashlib.sha256(content).hexdigest() != identity.get("index_sha256"):
        raise ValueError("Base index.html hash does not match IDENTIDADE.json")
    data = WASM.findall(content)
    if len(data) != 1:
        raise ValueError("Missing or ambiguous portable WASM script")
    wasm = base64.b64decode(data[0], validate=True)
    if not wasm.startswith(b"\x00asm") or hashlib.sha256(wasm).hexdigest() != identity.get("wasm_sha256"):
        raise ValueError("WASM does not match portable identity")
    return data[0].decode("ascii"), identity["wasm_sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="Directory with the portable index.html and IDENTIDADE.json")
    parser.add_argument("--graph", type=Path, default=HERE.parent.parent / "fixtures/visual-script/ronda-neon.json")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--title", default="Ronda Neon · objetivo por grafo")
    args = parser.parse_args()
    try:
        if not args.title.strip() or len(args.title) > 80 or any(ord(c) < 32 for c in args.title):
            raise ValueError("Invalid title")
        data = read_json(args.graph)
        g = Graph(data)
        safe = json.dumps(data, ensure_ascii=True, sort_keys=True).replace("<", "\\u003c")
        scripts = [
            (HERE.parent / "mossrail_visual_script_runtime.js").read_text(),
            (HERE / "visual-script-host.js").read_text(),
            BOOT.replace("@GRAPH@", safe),
        ]
        source = (HERE / "player.js").read_text()
        if any("</script" in js.lower() for js in [*scripts, source]):
            raise ValueError("Unexpected HTML closing script tag in embedded source")
        encoded, wasm_hash = verified_wasm(args.base)
        template = (HERE / "player.html").read_text()
        template = template.replace("</footer>", '</footer>\n<p id="portable-visual-script-status" role="status"></p>', 1)
        script_marker = "<script>@OF_JS@</script>"
        if template.count(script_marker) != 1:
            raise ValueError("Missing or ambiguous player script marker")
        template = template.replace(script_marker, "@OF_EXTRAS@\n" + script_marker, 1)
        extras = "\n".join("<script>" + js + "</script>" for js in scripts)
        substitutions = {"@OF_TITLE@": html.escape(args.title), "@OF_JS@": source,
                         "@OF_WASM@": encoded, "@OF_EXTRAS@": extras}
        markup = re.sub(r"@OF_(TITLE|JS|WASM|EXTRAS)@", lambda m: substitutions[m[0]], template)
        payload = markup.encode("utf-8")
        with args.out.open("xb") as handle:
            handle.write(payload)
        print(json.dumps(dict(ok=True, graph_revision=g.revision, wasm_sha256=wasm_hash,
                              index_sha256=hashlib.sha256(payload).hexdigest()), sort_keys=True))
        return 0
    except (GraphError, ValueError, OSError, AttributeError) as e:
        print("package-visual-script:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
