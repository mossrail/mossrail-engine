"""Browser acceptance test for the Mossrail scene editor and illustrated demo."""
import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("editor",type=Path)
    ap.add_argument("--screenshots",type=Path)
    args=ap.parse_args()
    src=args.editor.resolve().as_uri()
    errors=[]
    results=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM"],args=["--no-sandbox"])
        for name,w,h,touch in [("desktop",1672,941,False),("mobile",390,844,True),("landscape",844,390,True)]:
            p=browser.new_page(viewport={"width":w,"height":h},is_mobile=touch,has_touch=touch,accept_downloads=True)
            p.on("pageerror",lambda e:errors.append(str(e)))
            p.goto(src)
            loc=p.locator
            def use(selector):
                a=loc(selector)
                if touch:a.tap()
                else:a.click()
            p.wait_for_function("""() => document.querySelectorAll('#asset-grid .asset-item').length >= 8 &&
                document.querySelector('#canvas').getContext('2d').getImageData(
                Math.floor(document.querySelector('#canvas').width/2),
                Math.floor(document.querySelector('#canvas').height/2),1,1).data[2]>75""")
            assert p.title().startswith("Mossrail")
            assert p.evaluate("document.documentElement.scrollWidth===innerWidth")
            positions={a:loc('#'+a).bounding_box() for a in ("hierarchy","palco","inspector","project-dock")}
            if name=="desktop":
                assert positions["hierarchy"]["x"]<positions["palco"]["x"]<positions["inspector"]["x"]
                assert positions["project-dock"]["y"]>positions["palco"]["y"]
                assert positions["project-dock"]["x"]==positions["hierarchy"]["x"]
                assert positions["palco"]["width"]>2*positions["hierarchy"]["width"]
                assert positions["palco"]["height"]>=390
            else:
                assert positions["palco"]["y"]<positions["project-dock"]["y"]<positions["hierarchy"]["y"]
            thumbs=loc('#asset-grid canvas').evaluate_all("""nodes=>nodes.every(c=>{
                const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
                return d.some((x,i)=>i%4===3&&x===255);
            })""")
            assert thumbs
            if args.screenshots:
                args.screenshots.mkdir(parents=True,exist_ok=True)
                p.screenshot(path=str(args.screenshots/f"Mossrail_Editor_{name}.png"),animations="disabled")
            loc("#asset-search").fill("Cristal")
            assert loc("#asset-grid .asset-item").count()==3
            use("#asset-grid .asset-item:first-child")
            assert loc("#id").input_value()=="Cristal"
            use("#tab-console")
            assert loc("#console-log li").first.inner_text().endswith("Sprite em Cristal.")
            use("#tab-timeline")
            assert loc("#motion-time").is_visible()
            use("#transport-play")
            p.wait_for_function("Number(document.querySelector('#motion-time').value)>.06")
            assert loc("#stage-preview").get_attribute("aria-pressed")=="true"
            use("#transport-pause")
            pause=loc("#motion-time").input_value()
            use("#transport-stop")
            assert float(pause)>0 and loc("#stage-scene").get_attribute("aria-pressed")=="true"
            assert float(loc("#motion-time").input_value())==0
            with p.expect_download() as event:use("#export")
            export=json.loads(Path(event.value.path()).read_text())
            assert export["visual"]["motion"]["tracks"]["Jogador"]
            results.append({"viewport":[w,h],"touch_emulated":touch,"assets":True,"transport":True,"export":True})
            p.close()
        browser.close()
    assert not errors,errors
    print(json.dumps(results))

if __name__=="__main__":main()
