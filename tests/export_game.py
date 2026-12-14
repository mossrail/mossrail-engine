"""Run the exported Web game on touch; verify Android project and exact asset hashes."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
import zipfile

ROOT=Path(__file__).resolve().parents[1]
mini={"index.html":b'''<!doctype html><html lang="pt-BR"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<link rel=stylesheet href="ui.css"><title>Mesa</title><button id=roll>Jogar</button><output id=score>0</output><script src="logic.js"></script>''',
      "logic.js":b'''let turn=0;document.getElementById("roll").onclick=()=>document.getElementById("score").textContent=++turn;''',
      "ui.css":b'''button{min-width:44px;min-height:44px}'''}
with tempfile.TemporaryDirectory() as d:
    d=Path(d); game=d/"project";game.mkdir()
    for f,b in mini.items(): (game/f).write_bytes(b)
    (game/"segredo-nao-declarado.txt").write_text("não exportar arquivos não declarados")
    spec=d/"manifest.json"
    base={"version":1,"title":"Cena & 'Onda'","entry":"index.html","files":list(mini)}
    spec.write_text(json.dumps(base))
    def run(target,name,*flags):
        return subprocess.run([sys.executable,ROOT/"tools/export_game.py",target,game,
                               "--manifest",spec,"--out",d/name,*flags],capture_output=True,text=True)
    def ok(*args):
        p=run(*args)
        assert p.returncode==0,p.stderr
        q=json.loads(p.stdout)
        assert q["sha256"]==hashlib.sha256(Path(q["file"]).read_bytes()).hexdigest()
        return q
    ok("web","one.zip");ok("web","two.zip")
    assert (d/"one.zip").read_bytes()==(d/"two.zip").read_bytes()
    assert run("web","one.zip").returncode==1
    ok("android-project","android.zip","--app-id","br.oficina.prova")
    assert run("android-project","unsafe.zip","--app-id","br.package.invalido").returncode==1
    for archive,prefix in [("one.zip",""),("android.zip","app/src/main/assets/game/")]:
        with zipfile.ZipFile(d/archive) as z:
            assert "segredo-nao-declarado.txt" not in z.namelist()
            meta=json.loads(z.read("oficina-game.json"))
            for file,payload in mini.items():
                assert z.read(prefix+file)==payload
                assert meta["files"][file]==hashlib.sha256(payload).hexdigest()
            if prefix:
                man=ET.fromstring(z.read("app/src/main/AndroidManifest.xml"))
                assert man.find("uses-permission") is None
                assert ET.fromstring(z.read("app/src/main/res/values/strings.xml")).find("string").text==chr(34)+"Cena & "+chr(92)+chr(39)+"Onda"+chr(92)+chr(39)+chr(34)
                java=z.read("app/src/main/java/br/oficina/prova/MainActivity.java").decode()
                for phrase in ("package br.oficina.prova;", "/index.html","setAllowFileAccess(false)","setAllowContentAccess(false)","setBlockNetworkLoads(true)"):
                    assert phrase in java
                assert "addJavascriptInterface" not in java
                assert b"compileSdk 35" in z.read("app/build.gradle")
    for patch in ({"files":["index.html"]},{"files":["../private","index.html"]},
                  {"files":list(mini)+["logic.js"]},{"entry":"unknown.html"}):
        spec.write_text(json.dumps({**base,**patch}))
        assert run("web","invalid.zip").returncode==1 and not (d/"invalid.zip").exists()
    spec.write_text(json.dumps(base))
    (game/"logic.js").unlink()
    (game/"logic.js").symlink_to(d/"manifest.json")
    assert run("web","invalid.zip").returncode==1
    print("Game export: repeatable Web ZIP, exact hashes, declared assets only, rejects missing/duplicate/escaping paths; Android source structure verified")
    if "--browser" in sys.argv:
        from functools import partial
        from playwright.sync_api import sync_playwright
        web=d/"web";web.mkdir()
        with zipfile.ZipFile(d/"one.zip") as z: z.extractall(web)
        server=http.server.ThreadingHTTPServer(("127.0.0.1",0),
            partial(http.server.SimpleHTTPRequestHandler,directory=web))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                b=p.chromium.launch(executable_path=os.getenv("CHROMIUM"),args=["--no-sandbox"])
                page=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
                page.goto(f"http://127.0.0.1:{server.server_port}/index.html")
                page.get_by_role("button",name="Jogar").tap()
                assert page.locator("#score").text_content()=="1"
                b.close()
        finally:
            server.shutdown();server.server_close()
        print("Game export: Web package executed from extracted ZIP in touch-emulated Chromium")
