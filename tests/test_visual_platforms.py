#!/usr/bin/env python3
"""Compare actual native PNG RGBA to the Chromium WASM canvas at multiple viewports."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
KEYS = {"left": 1, "right": 2, "up": 4, "down": 8, "jump": 16, "interact": 32}
TICKS = (0, 19, 88, 178, 199)
VIEWPORTS = (
    ("desktop", 980, 680, False, 1),
    ("portrait", 390, 844, True, 2),
    ("landscape", 600, 360, True, 2),
)
CHECK = """masks => {
  OficinaPortable.replay(masks);
  const canvas = document.querySelector('#screen');
  const rect = canvas.getBoundingClientRect();
  const bytes = canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
  let output = '';
  for (let i=0;i<bytes.length;i+=8192) output+=String.fromCharCode(...bytes.subarray(i,i+8192));
  return {pixels:btoa(output), width:canvas.width, height:canvas.height, box:[rect.x,rect.width,rect.height],
          viewport:[innerWidth,innerHeight], hasOverflow:document.documentElement.scrollWidth>innerWidth,
          dpr:devicePixelRatio};
}"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", required=True, type=Path, help="Verified standalone Web portable build")
    ap.add_argument("--engine", type=Path, default=ROOT / "build/engine")
    ap.add_argument("--chromium", default=os.environ.get("CHROMIUM"))
    ap.add_argument("--project", type=Path, default=ROOT / "demos/portable/ronda-neon/project.json")
    ap.add_argument("--input", type=Path, default=ROOT / "demos/portable/ronda-neon/input.json")
    a = ap.parse_args()
    entry = a.build.resolve() / "index.html"
    stamp = json.loads((entry.parent / "IDENTIDADE.json").read_text())
    web_hash = hashlib.sha256(entry.read_bytes()).hexdigest()
    assert web_hash == stamp["index_sha256"]
    raw_input = json.loads(a.input.read_text())
    events = {r["frame"]: sum(KEYS[k] for k in r["keys"]) for r in raw_input["events"]}
    masks = []
    mask = 0
    for tick in range(max(TICKS) + 1):
        mask = events.get(tick, mask)
        masks.append(mask)
    with tempfile.TemporaryDirectory(prefix="mossrail-visual-parity-") as temp:
        path = Path(temp)
        subprocess.run([a.engine.resolve(), "--project", a.project.resolve(), "--input", a.input.resolve(),
                        "--frames", str(len(masks)), "--scale", "1", "--capture", "1", "--screenshots", "1",
                        "--out", path], cwd=ROOT, check=True, timeout=90, capture_output=True)
        native = {}
        for tick in TICKS:
            with Image.open(path / f"frame_{tick:05}.png") as image:
                native[tick] = (image.size, image.convert("RGBA").tobytes())
    checks = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=a.chromium, args=["--no-sandbox"])
        try:
            for name, width, height, mobile, dpr in VIEWPORTS:
                page = b.new_page(viewport={"width": width, "height": height}, is_mobile=mobile,
                                  has_touch=mobile, device_scale_factor=dpr, offline=True)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(entry.as_uri())
                page.wait_for_function("typeof globalThis.OficinaPortable === 'object'")
                for tick in TICKS:
                    actual = page.evaluate(CHECK, masks[:tick + 1])
                    (w, h), rgba = native[tick]
                    measured = base64.b64decode(actual.pop("pixels"), validate=True)
                    assert (actual["width"], actual["height"]) == (w, h)
                    assert len(rgba) == len(measured) == 4 * w * h
                    assert rgba == measured, (name, tick, sum(a != b for a, b in zip(rgba, measured)))
                    x, w_css, h_css = actual["box"]
                    assert h_css > 0 and w_css > 0 and abs(w_css / h_css - w / h) < .02, actual
                    assert x >= 0 and x + w_css <= actual["viewport"][0] + 1 and not actual["hasOverflow"], actual
                assert not errors
                checks.append({"viewport": name, "size": [width, height], "DPR": dpr,
                               "frames": len(TICKS), "RGBA_bytes_compared": sum(len(x[1]) for x in native.values())})
                page.close()
        finally:
            b.close()
    print(json.dumps({"schema": "mossrail.visual-platforms/v1", "ticks": TICKS, "checks": checks,
                      "native_and_wasm_rgba_equal": True, "index_sha256": web_hash,
                      "physical_mobile": False, "offline": True}, sort_keys=True))


if __name__ == "__main__":
    main()
