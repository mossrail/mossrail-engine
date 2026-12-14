"""Prove deterministic packaging, validation, Linux launch and optional mobile Web UI."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ENGINE=Path(sys.argv[1]).resolve()
BROWSER="--browser" in sys.argv[2:]
with tempfile.TemporaryDirectory() as td:
    d=Path(td); scene=d/"scene.json"
    tricky="</script><img id='wrong'>"
    scene.write_text(json.dumps({"version":1,"nodes":[
        {"id":"child","parent":tricky,"local":{"position":[2,3]}},
        {"id":tricky,"local":{"position":[12,7]}}]}))
    expected=json.loads(subprocess.check_output([ENGINE,"scene-graph","resolve",scene]))
    def export(target,out,src=scene):
        return subprocess.run([sys.executable, ROOT/"tools/export_scene.py",target,src,
                               "--out",out,"--engine",ENGINE,"--title","Cena <QA>"],
                              capture_output=True, text=True, timeout=30)
    web=d/"scene.html"; web2=d/"scene2.html"; bundle=d/"desktop.zip"
    for target,out in [("web",web),("web",web2),("linux-x64",bundle)]:
        r=export(target,out)
        assert r.returncode==0,r.stderr
        assert json.loads(r.stdout)["sha256"]==hashlib.sha256(out.read_bytes()).hexdigest()
    assert web.read_bytes()==web2.read_bytes()
    assert tricky not in web.read_text()
    old=web.read_bytes()
    assert export("web",web).returncode and web.read_bytes()==old
    invalid=d/"invalid.json"; invalid.write_text('{"version":1,"nodes":[{"id":"x","parent":"missing"}]}')
    not_written=d/"must-not-exist.html"
    assert export("web",not_written,invalid).returncode and not not_written.exists()
    dest=d/"desktop"; dest.mkdir()
    with zipfile.ZipFile(bundle) as z:
        manifest=json.loads(z.read("oficina-export.json"))
        for name,s in manifest["files"].items(): assert hashlib.sha256(z.read(name)).hexdigest()==s
        # Use the packaged Unix permission bits; equivalent to normal unzip.
        for i in z.infolist():
            p=Path(z.extract(i,dest))
            os.chmod(p,i.external_attr>>16 & 0o777)
    actual=json.loads(subprocess.check_output([dest/"run.sh"], cwd=d))
    assert actual==expected
    print("Export: byte-identical HTML, graph validation, preserved existing file, bundle SHA-256 and native Linux launch")
    if BROWSER:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"),args=['--no-sandbox'])
            page=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            errors=[]; network=[]
            page.on("pageerror", lambda e:errors.append(str(e)))
            page.on("request",lambda r:network.append(r.url) if r.url.startswith(("http://","https://")) else None)
            page.goto(web.as_uri())
            page.get_by_role("button",name="child",exact=True).tap()
            assert page.locator("#selection").text_content()=="child · X 14 · Y 10 · Filho de "+tricky
            assert page.locator("#wrong").count()==0
            assert page.locator("svg .node.selected").count()==1
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            assert not errors and not network, (errors,network)
            browser.close()
        print("Export Web: opened from disk in touch-emulated Chromium, tap, no overflow, no network or JS error")
