import argparse,copy,json,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_grid import sha
from mossrail_art_memory import append,query,run,validate
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    root=Path(t);ref=root/'source.png'
    ref.write_bytes((ROOT/'demos/portable/ronda-neon-gerador/art/game/viajante.png').read_bytes())
    pin=dict(path=ref.name,sha256=sha(ref.read_bytes()))
    db={'schema':'mossrail.art-memory/v1','history':[]}
    for i,(k,kind,tags) in enumerate([('world-guide','guide',['*']),('palette-choice','decision',['player','actors']),('approved-pose','approved-example',['player']),('boss-exception','exception',['boss'])]):
        row=dict(id=k,kind=kind,text=f'Persisted artistic record for {k}',version=1,selectors=tags,dependencies=[pin] if i==2 else [])
        db=append(root,db,dict(expect_head=validate(db),record=row))
    new=dict(id='palette-choice',kind='decision',text='Revision two: preserve red clothing accents',version=2,selectors=['player','actors'],dependencies=[])
    old=copy.deepcopy(db);db=append(root,db,dict(expect_head=validate(db),record=new))
    assert not query(root,db,'player')['stale_ids']
    assert {q['id']:q['version'] for q in query(root,db,'player',revision=4)['records']}['palette-choice']==1
    ref.write_bytes(b'fixture replacement')
    src=root/'memory.json';j=root/'query.json';o=root/'review.zip'
    src.write_text(json.dumps(db));j.write_text(json.dumps({'asset':'player'}));_,r=run('query',root,src,j,o)
    assert r['stale_ids']==['approved-pose'] and {q['id']:q['version'] for q in r['records']}=={'world-guide':1,'palette-choice':2,'approved-pose':1}
    with zipfile.ZipFile(o) as z:assert json.loads(z.read('memory.json'))==db
    assert {q['id'] for q in query(root,db,'boss')['records']}=={'world-guide','boss-exception'}
    try:append(root,db,dict(expect_head=validate(old),record=new));raise AssertionError('stale write allowed')
    except ValueError as e:assert 'stale' in str(e)
    db['history'][0]['record']['text']='tampered'
    try:validate(db);raise AssertionError('tampered record accepted')
    except ValueError as e:assert 'hash chain' in str(e)
a.evidence.write_text(json.dumps({'section':186,'active_rules':[q['id'] for q in r['records'] if q['active']],'stale_refs':r['stale_ids'],'historic_version':1,'current_version':2,'bad_chain_and_stale_write_rejected':True},indent=2)+'\n')
