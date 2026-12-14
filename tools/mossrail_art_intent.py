"""§173: versioned artistic intent and independent review envelope."""
import argparse,io,json
from pathlib import Path
from PIL import Image
from mossrail_art_palette_registry import canonical,name
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_clusters import read

def validate_intent(d):
    name(d['asset']);name(d['author'])
    need(type(d['version']) is int and d['version']>=1,'invalid intent revision')
    for k in ('narrative_purpose','gameplay_function','choice_rationale'):
        need(isinstance(d[k],str) and 15<=len(d[k].strip())<=2000,'missing explicit artistic intent: '+k)
    crit={}
    for r in d['criteria']:
        k=name(r['id']);need(k not in crit and 12<=len(r['expectation'].strip())<=2000 and r['assessment'] in ('technical','independent-visual','human-observation'),'invalid acceptance criterion')
        crit[k]=r
    need(1<=len(crit)<=24 and any(r['assessment'] in ('independent-visual','human-observation') for r in crit.values()),
        'intent requires a qualitative criterion, not only metrics')
    return crit
def verify(d,review):
    crit=validate_intent(d);pin=sha(canonical(d))
    record={'operation':'art.173','asset':d['asset'],'version':d['version'],'intent_sha256':pin,'status':'awaiting-independent-review'}
    if review is None:return record
    reviewer=name(review['reviewer'])
    need(reviewer!=d['author'] and review['intent_sha256']==pin,'review must come from a distinct reviewer and the current intent revision')
    rows={}
    for q in review['criteria']:
        k=q['id'];need(k in crit and k not in rows and q['result'] in ('pass','fail','needs-review') and 12<=len(q['observation'].strip())<=3000,'invalid criterion review')
        need(q['result']!='pass' or crit[k]['assessment']!='human-observation' or review.get('human_witness',False) is True,'human criterion requires declared observation')
        rows[k]=q
    need(set(rows)==set(crit),'all criteria require an explicit review')
    status='reviewed' if all(r['result']=='pass' for r in rows.values()) else 'changes-or-review-required'
    return dict(record,status=status,reviewer=reviewer,criteria=list(rows.values()),
        scope='review provenance is asserted by caller; this validates identity separation and manifest binding, not reviewer authentication')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('intent',type=Path);p.add_argument('out',type=Path);p.add_argument('--review',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.intent.read_text());r=json.loads(a.review.read_text()) if a.review else None
        result=verify(d,r);pictures=[];root=a.intent.resolve().parent
        for source in d['references']:
            q=(root/source['path']).resolve();need(q.is_relative_to(root),'intent reference outside source root')
            raw,av=read(q);need(sha(raw)==source['sha256'],'reference pin mismatch')
            pictures.append(Image.fromarray(av))
        need(1<=len(pictures)<=8 and max(im.height for im in pictures)*(sum(im.width for im in pictures)+len(pictures))<=2_000_000,'reference preview quota')
        view=Image.new('RGBA',(sum(im.width for im in pictures)+len(pictures)-1,max(im.height for im in pictures)),(21,28,39,255));x=0
        for im in pictures:view.alpha_composite(im,(x,0));x+=im.width+1
        o=io.BytesIO();view.save(o,format='PNG')
        files={'intent.json':canonical(d),'report.json':canonical(result),'preview.png':o.getvalue()}
        if r is not None:files['independent-review.json']=canonical(r)
        rawzip(a.out,files);print(json.dumps(result))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Intent: '+str(e)+'\n')
if __name__=='__main__':main()
