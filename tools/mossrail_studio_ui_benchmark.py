"""Turn the offline browser receipts into a mockup/contrast design gate."""
import argparse,json,re
from pathlib import Path
from mossrail_studio_ui_audit import review
from mossrail_document import sha
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'fixtures/studio-grade/interface'
def run(browser):
    css=(D/'ronda-post.css').read_text()
    tokens=dict(re.findall(r'--([a-z-]+):(#[a-fA-F0-9]{6})',css))
    pairs=[{'id':i,'foreground':fg,'background':bg,'min_ratio':m} for i,fg,bg,m in
           [('title','text','base',4.5),('panel-copy','muted','panel',4.5),('primary','dark','cyan',4.5),
            ('focus','warn','panel',3),('warning','warn','warn-bg',4.5),('secondary','cyan','base',4.5)]]
    # Coarsely measured off the authored ImageGen raster, scaled from its
    # original viewport. CSS control labels are specified independently.
    raw=[('title','heading','Posto Leste',[85,118,425,60],95),
         ('mission','region','Missão atual',[34,282,900,585],145),
         ('notes','complementary','Notas do posto',[958,282,596,585],145),
         ('continue','button','Continuar',[62,765,423,74],130),
         ('route','button','Rever rota',[510,765,399,74],140)]
    scale=1280/1586
    expected=[{'id':id,'role':role,'name':label,'rect':[round(v*scale) for v in rect],
               'focusable':role=='button','tolerance_px':tol} for id,role,label,rect,tol in raw]
    desktop=next(x for x in browser['evidence'] if x['name']=='desk')
    checked=review(tokens,pairs,expected,desktop['observed'],viewport=desktop['viewport'])
    mock=(D/'ronda-mock-imagegen.png').read_bytes()
    assert all(q['ok'] for q in checked['contrast_pairs'])
    assert checked['layout']['ok'], checked['layout']['rows']
    assert browser['schema']=='mossrail.studio-ui-browser/v1' and len(browser['evidence'])==3
    return {'schema':'mossrail.studio-ui-proof/v1','imagegen_mock_sha256':sha(mock),'desktop_mock_comparison':checked,
            'browser':browser,'scope':'Geometry comparison to image-derived visual target; no pixel identity or physical phone/controller proof.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('browser');opts=p.parse_args()
    print(json.dumps(run(json.loads(Path(opts.browser).read_bytes())),ensure_ascii=False,indent=2))
