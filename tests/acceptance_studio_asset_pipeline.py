"""Reconstruction acceptance: incremental rebuild, approval and content dedup."""
import hashlib,io,json,sys,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from mossrail_studio_asset_pipeline import pipeline
def sha(b):return hashlib.sha256(b).hexdigest()
def run():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);(root/'assets').mkdir()
        assets=[];ann={}
        for i in range(192):
            id=f'item-{i:03}';path=f'assets/{id}.json';b=json.dumps({'i':i if i!=191 else 0}).encode()
            (root/path).write_bytes(b);h=sha(b)
            assets.append({'id':id,'path':path,'sha256':h,'kind':'data','deps':['item-007'] if i==8 else [],
                           'license':'CC0-1.0','origin':'authored','author':'Mossrail synthetic test data'})
            ann[id]={'caption':'Local recipe','kind':'data','variant_of':'item-000' if i==191 else None,
                     'max_bytes':4096,'tags':['night','alley'] if i==7 else [],'approved_sha256':h}
        plan={'schema':'mossrail.asset-build/v1','profile':{'platform':'desktop','max_image_edge':1024,'thumb_edge':48,
              'compression':6,'audio_rate':24000},'assets':assets}
        def write():
            for n,doc in [('plan',plan),('meta',ann)]:(root/(n+'.json')).write_text(json.dumps(doc))
        write();a=pipeline(root,'plan.json','meta.json','cache',query='beco noite',out='old.json',package='old.zip')
        assert a['ready'] and a['search'][0]['id']=='item-007' and a['entries'][0]['key']==a['entries'][-1]['key']
        b=b'{"i":7,"revision":2}';row=assets[7];(root/row['path']).write_bytes(b);row['sha256']=sha(b);write()
        f=pipeline(root,'plan.json','meta.json','cache',prior='old.json',out='changed.json')
        assert not f['ready'] and f['entries'][7]['approval']=='stale'
        changed=[k for k,v in f['build'].items() if not v]
        assert changed==['item-007','item-008'] and all(f['entries'][i]['version']==2 for i in (7,8))
        assert [r['id'] for r in a['entries']]==[r['id'] for r in f['entries']]
        assert f['entries'][-1]['variant_of']=='item-000'
        ann['item-007']['approved_sha256']=row['sha256'];write()
        f=pipeline(root,'plan.json','meta.json','cache',prior='changed.json',package='new.zip')
        r=pipeline(root,'plan.json','meta.json','cache',prior='changed.json',package='repeat.zip')
        zipped=(root/'new.zip').read_bytes();assert zipped==(root/'repeat.zip').read_bytes()
        assert f['ready'] and all(f['build'].values())
        with zipfile.ZipFile(io.BytesIO(zipped)) as z:
           objects=[x for x in z.namelist() if x.startswith('objects/')]
           assert all(sha(z.read(x))==x.split('/')[1] for x in objects) and len(objects)<sum(len(e['artifacts']) for e in f['entries'])
        return {'section':103,'passed':True,'reconstructed_on_verified_original_base':True,'assets':192,'cache_misses_after_edit':changed,
                'warm_hits':sum(f['build'].values()),'stable_ids':192,'unique_bundle_objects':len(objects),'package_sha256':sha(zipped),
                'approval_waits_for_new_source_pin':True,'provenance_scope':'declared licenses, not independent rights verification'}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
