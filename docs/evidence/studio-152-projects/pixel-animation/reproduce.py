import hashlib,io,json,shutil,subprocess,sys,time
from pathlib import Path
from PIL import Image
home=Path(__file__).resolve().parent; stage=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else home/'gameplay-final'
out.mkdir(exist_ok=False)
source=stage/'demos/portable/ronda-neon-gerador'
engine=stage/'build/engine'
charset='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(p):return sha(p.read_bytes())
def load(p):return json.loads(p.read_bytes())
def write(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def tree(root):return {str(p.relative_to(root)):pin(p) for p in sorted(root.rglob('*')) if p.is_file()}
def norm_nearest(rgb,colors):
    return min(range(len(colors)),key=lambda i:sum((a-b)**2 for a,b in zip(rgb,colors[i])))
start=time.monotonic()
control_src=tree(source)
control=out/'control'; treated=out/'variant'
for dest in (control,treated):shutil.copytree(source,dest)
project=load(control/'project.json'); sprite=project['player']['sprite']; original_path=project['sprites'][sprite]; orig=load(control/original_path)
assert orig['frames'][0]['pivot']==[7,29] and orig['frames'][0]['hitbox']==[-4,-7,8,7]
assert orig['size']==[14,30] and orig['palette']==project['palette']
# Source is the already verified §123 output, without altering its PNGs or authored clocks.
proof=stage/'docs/evidence/studio-123-animation'
with __import__('zipfile').ZipFile(proof/'ronda-animation.zip') as bundle:
    raw=bundle.read('animation.apng')
assert sha(raw)=='bde45c4d7465728ce9fc928962ddedb027f5d3efe68775bc8c4c537e690cb41e'
report_path=proof/'report.json'
timeline=load(report_path)['timeline']
im=Image.open(io.BytesIO(raw))
assert im.n_frames==len(timeline)==8
expanded=[]
for i,f in enumerate(timeline):
    im.seek(i); src=im.convert('RGBA'); assert sha(src.tobytes())==f['rgba_sha256']
    mask=src.getchannel('A').point(lambda v: 255 if v>=128 else 0); box=mask.getbbox(); assert box
    expanded.append((f,box,src.crop(box)))
# All cels use the same output width-constrained scale, keep original collision/pivot.
ow,oh=orig['size']; px,py=orig['frames'][0]['pivot']; hitbox=orig['frames'][0]['hitbox']
maxw=max(c.width for _,_,c in expanded); maxh=max(c.height for _,_,c in expanded)
ratio=min(ow/maxw,oh/maxh)
colors=[tuple(bytes.fromhex(x[1:])) for x in project['palette']]
frames=[]; measured=[]; prev=0
for f,box,src in expanded:
    w,h=max(1,round(src.width*ratio)),max(1,round(src.height*ratio))
    c=src.resize((w,h),Image.Resampling.NEAREST)
    x,y=max(0,min(ow-w,px-w//2)),py+1-h
    canvas=Image.new('RGBA',(ow,oh)); canvas.paste(c,(x,y))
    encoded=[]; opaque=0; err=0
    for j in range(oh):
        row=[]
        for i in range(ow):
            r,g,b,a=canvas.getpixel((i,j))
            if a<128:row.append('.');continue
            idx=norm_nearest((r,g,b),colors)
            err+=sum((u-v)**2 for u,v in zip((r,g,b),colors[idx])); opaque+=1; row.append(charset[idx])
        encoded.append(''.join(row))
    stop=((f['start_ms']+f['duration_ms'])*60+500)//1000
    assert stop>prev and opaque>0
    frames.append({'pixels':encoded,'frame_duration':stop-prev})
    measured.append({'source_frame':f['frame'],'source_bbox':box,'native_sprite_at':[x,y],'native_crop_size':[w,h],'native_pixels':opaque,'palette_srgb_squared_error':err,'tick_start':prev,'tick_end':stop,'duration_ms_source':f['duration_ms'],'rows_sha256':sha('\n'.join(encoded).encode())})
    prev=stop
assert len({x['rows_sha256'] for x in measured})>=3
write(treated/original_path,{'pivot_point':[px,py],'hitbox':hitbox,'frames':frames})
assert all(control_src[k]==v for k,v in tree(treated).items() if k!=original_path)
assert tree(control)==control_src
commands=[]; timings={}
for name,root in [('control',control),('variant',treated)]:
    # Scale 1 native pixels and every screenshot to prove the timeline played, not only one snapshot.
    args=[str(engine),'--project','project.json','--input','input.json','--frames','200','--out','proof','--scale','1','--capture','1','--screenshots','1','--ecs','1']
    commands.append({'cwd':str(root),'args':args}); t=time.monotonic()
    result=subprocess.run(args,cwd=root,capture_output=True,timeout=120,check=True)
    (out/(name+'.stdout')).write_bytes(result.stdout)
    timings[name]=round(time.monotonic()-t,4)
left=control/'proof'; right=treated/'proof'
lt=(left/'telemetry.json').read_bytes(); rt=(right/'telemetry.json').read_bytes()
trace=json.loads(lt); variant_trace=json.loads(rt)
visual_warn_changes=[]
for baseline, changed in zip(trace['frames'],variant_trace['frames'],strict=True):
    for a,b in zip(baseline['warnings'],changed['warnings'],strict=True):
        if a==b: continue
        assert a.keys()==b.keys() and a.get('type')==b.get('type')=='sprite_overlap'
        assert 'player' in (a.get('back'),a.get('front'))
        assert {k:v for k,v in a.items() if k!='pixels'}=={k:v for k,v in b.items() if k!='pixels'}
        visual_warn_changes.append({'frame':baseline['frame'],'before_pixels':a.pop('pixels'),'after_pixels':b.pop('pixels')})
assert trace==variant_trace
normalized_telemetry_sha=sha(json.dumps(trace,sort_keys=True,separators=(',',':')).encode())
summaries=[]
for i in range(200):
    l=Image.open(left/f'frame_{i:05d}.png').convert('RGBA'); r=Image.open(right/f'frame_{i:05d}.png').convert('RGBA')
    assert l.size==r.size
    a,b=l.tobytes(),r.tobytes()
    diff=sum(a[j:j+4]!=b[j:j+4] for j in range(0,len(a),4))
    summaries.append({'frame':i,'pixels_changed':diff})
assert any(q['pixels_changed'] for q in summaries)
# Clock evidence: predicted native cel at measured sample indices across a full period.
clock=[{'tick':m['tick_start'],'source_frame':m['source_frame'],'rows_sha256':m['rows_sha256'],'live_render_pixels_changed':summaries[m['tick_start']]['pixels_changed']} for m in measured]
assert all(c['live_render_pixels_changed']>0 for c in clock)
assert tree(source)==control_src
ecs={f.name:pin(f) for f in left.glob('*ecs*') if f.is_file()}
assert all(pin(right/name)==p for name,p in ecs.items())
proof={'schema':'mossrail.studio-152-pixel-gameplay-handoff/v1','source_project':str(source),'engine':str(engine),'engine_sha256':pin(engine),'imagegen_source':{'animation_source':'fixtures/studio-grade/sprite-replay/cels-imagegen.png','sha256':pin(stage/'fixtures/studio-grade/sprite-replay/cels-imagegen.png')},'apng_sha256':sha(raw),'animation_report_sha256':pin(report_path),'gameplay':{'named_player_sprite':sprite,'project_unchanged_sha256':pin(control/'project.json'),'input_sha256':pin(control/'input.json'),'original_asset':original_path,'original_sprite_sha256':pin(control/original_path),'variant_sprite_sha256':pin(treated/original_path),'unchanged_pivot':[px,py],'unchanged_collision_hitbox':hitbox,'native_size':[ow,oh],'raw_telemetry_byte_identical':lt==rt,'gameplay_telemetry_identical':True,'normalized_gameplay_telemetry_sha256':normalized_telemetry_sha,'raw_telemetry_sha256':{'control':sha(lt),'variant':sha(rt)},'only_removed_visual_warning_pixel_fields':visual_warn_changes,'ecs_equal_files':ecs,'frames':len(trace['frames']),'goal_frames':[r['frame'] for r in trace['frames'] if any(e['type']=='goal' for e in r['events'])],'native_frame_size':l.size,'different_render_frames':sum(r['pixels_changed']>0 for r in summaries),'changed_pixels_total':sum(r['pixels_changed'] for r in summaries),'native_animation_cycle_ticks':prev,'cel_map':measured,'clock':clock},'render_diffs':summaries,'commands':commands,'seconds':{**timings,'total':round(time.monotonic()-start,4)},'limits':['Gameplay derivative deliberately nearest-fitted to 14×30; indexed 64-color sRGB matching and binary alpha 128 lose source colors and translucent samples. APNG source unchanged.','Original millisecond exposures rounded by cumulative 60-Hz clock; 740ms authored becomes 44 native ticks.','Gameplay evidence is the frozen Ronda Neon replay only; not a subjective visual quality claim.']}
write(out/'receipt-gameplay.json',proof)
print(json.dumps({'receipt':str(out/'receipt-gameplay.json'),'seconds':proof['seconds'],'goal':proof['gameplay']['goal_frames'],'frames':proof['gameplay']['different_render_frames'],'changed_pixels':proof['gameplay']['changed_pixels_total']}))
