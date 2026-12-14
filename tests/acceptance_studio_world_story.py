"""One ecological traversal with eviction, revisit and a fresh checkpoint session."""
import io,json,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def test(out):
    p=subprocess.run([sys.executable,'tools/mossrail_studio_world_story.py','--job','fixtures/studio-grade/world-story/ridge-and-sluice.json','--zip'],
                     cwd=ROOT,check=True,capture_output=True,timeout=18)
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        d=json.loads(z.read('review.json')); eco=d['ecology']; t=d['tour']; t2=d['fresh_session_retry']
        assert eco['ok'] and len(eco['placements'])==8 and eco['npcs'][0]['transition_count']>4
        assert {q['biome'] for q in eco['placements']}=={'floodplain','grove','ridge'}
        for q in eco['placements']:
            r=q['reason']; assert r['matched_elevation'][0]<=r['cell_elevation']<=r['matched_elevation'][1]
            assert r['matched_moisture'][0]<=r['cell_moisture']<=r['matched_moisture'][1]
        assert d['traversal_steps']==255 and t['peak_resident']<=3 and t['required_chunk_always_resident']
        assert len(d['biome_transitions'])==4 and t['frames'][-1]['visible_count']==1
        assert t2['frames'][-1]['visible_sha256']==t['frames'][-1]['visible_sha256']
        assert t['snapshot']==t2['snapshot'] and t['snapshot']['edits']['water-gate']['survey-mark-read']
        board=d['existing_open_world'];assert board['evictions']>0 and board['loads']>0 and board['misses']==0
        assert len({f['weather'] for f in board['frames']})>=2
        for q in ('water-gate','moss-bank','ridge-lookout'):
            b=z.read(q+'.png'); assert Image.open(io.BytesIO(b)).size==(240,128)
            if out:
                out.mkdir(parents=True,exist_ok=True);(out/(q+'.png')).write_bytes(b)
        return d
if __name__=='__main__':
    print(json.dumps(test(Path(sys.argv[1]) if len(sys.argv)==2 else None),ensure_ascii=False,indent=2))
