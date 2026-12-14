"""Web QA: import logical map, paint by touch, undo and verify stored scene."""
import json,os,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
editor=Path(__file__).resolve().parents[1]/"tools"/"scene-editor.html"
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ["CHROMIUM"],args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,accept_downloads=True)
    failures=[];page.on("pageerror",lambda e:failures.append(str(e)))
    page.goto(editor.as_uri())
    data={"version":1,"nodes":[{"id":"raiz"}],"visual":{
          "map":{"tile":16,"rows":["...","...","..."],"palette":{"#":"#cf7f47",".":"#2d7959"}},
          "camera":{"x":24,"y":24,"width":48,"height":48}}}
    page.locator("#file").set_input_files({"name":"tiles.json","mimeType":"application/json",
                                         "buffer":json.dumps(data).encode()})
    page.get_by_text("Importei 1 nós de tiles.json.",exact=True).wait_for()
    def download():
        with page.expect_download() as event:
            page.get_by_role('button',name='Exportar',exact=True).tap()
        return json.loads(Path(event.value.path()).read_text())
    page.get_by_role("button",name="Pintar tile",exact=True).tap()
    page.locator("#map-brush").select_option("#")
    bounds=page.locator("#canvas").bounding_box()
    page.touchscreen.tap(bounds['x']+bounds['width']/2,bounds['y']+bounds['height']/2)
    assert download()['visual']['map']['rows'][1]==".#."
    page.get_by_role("button",name="Desfazer",exact=True).tap()
    assert download()['visual']['map']['rows'][1]=="..."
    assert not failures,failures
    browser.close()
print("Editor tile painting: paint via touch, export and undo verified")
