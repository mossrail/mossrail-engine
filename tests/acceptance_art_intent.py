import argparse,copy,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_intent import verify,sha,canonical
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);p.add_argument('--real-review',type=Path);a=p.parse_args()
base=ROOT/'demos/portable/ronda-neon-gerador/art/game'
with tempfile.TemporaryDirectory() as t:
    w=Path(t);src=w/'hero.png';src.write_bytes((base/'viajante.png').read_bytes())
    d={'asset':'ronda-viajante','version':1,'author':'dot-author',
       'narrative_purpose':'Preservar a identidade do mensageiro no mundo do Ronda Neon.',
       'gameplay_function':'Avatar reconhecível em movimento ao lado do guardião.',
       'choice_rationale':'Conservar o cachecol quente e testar o sprite 14×30, sem ampliar no preview nativo.',
       'criteria':[{'id':'distinct-outline','expectation':'O viajante e o guardião não têm silhuetas idênticas no tamanho nativo.','assessment':'technical'},
          {'id':'accessory','expectation':'O conceito preserva o acessório central quente como sinal de identidade.','assessment':'independent-visual'},
          {'id':'human-limit','expectation':'Não generalizar a percepção de jogadores sem teste humano.','assessment':'independent-visual'}],
       'references':[{'path':src.name,'sha256':sha(src.read_bytes())}]}
    assert verify(d,None)['status']=='awaiting-independent-review'
    assert a.real_review is not None
    agreed=json.loads(a.real_review.read_text());r=dict(agreed,intent_sha256=sha(canonical(d)))
    assert verify(d,r)['reviewer']!='dot-author'
    for bad in (dict(r,reviewer=d['author']),dict(r,intent_sha256='0'*64),dict(r,criteria=r['criteria'][:-1])):
        try:verify(d,bad)
        except ValueError:pass
        else:raise AssertionError('invalid review accepted')
    invalid=copy.deepcopy(d)
    for c in invalid['criteria']:c['assessment']='technical'
    try:verify(invalid,None)
    except ValueError:pass
    else:raise AssertionError('metrics-only intent accepted')
    i=w/'intent.json';i.write_bytes(canonical(d));j=w/'review.json';j.write_bytes(canonical(r))
    z=w/'witness.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_intent.py'),str(i),str(z),'--review',str(j)],check=True,capture_output=True)
    with zipfile.ZipFile(z) as out:assert json.loads(out.read('report.json'))['reviewer']==r['reviewer']
    evidence={'section':173,'review':verify(d,r),'separate_reviewer_and_pinned_intent':True,
              'metrics_only_stale_self_review_and_incomplete_rejected':True,'asset_source_sha':sha(src.read_bytes())}
a.evidence.write_text(json.dumps(evidence,indent=2)+'\n');print(evidence)
