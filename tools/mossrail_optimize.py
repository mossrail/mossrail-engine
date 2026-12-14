"""Run explicit before/after experiments without mutating source projects."""
from hashlib import sha256
import importlib
from mossrail_document import decode, encode, fail

PARTS=('render','stream','media','geometry','schedule','quality','effects','hlod','precompile','prune')
SCHEMA='mossrail.optimization-plan/v1'

def need(ok,msg):
    if not ok:fail('MR_OPTIMIZE_PLAN',msg)

def run(root,plan,part=None):
    raw,_=root.read(plan,512*1024)
    spec=decode(raw)
    need(type(spec) is dict and {'schema','cases'}==spec.keys() and spec['schema']==SCHEMA
         and type(spec['cases']) is dict and bool(spec['cases']) and set(spec['cases'])<=set(PARTS),
         'Expected typed optimization plan and registered case names.')
    cases=spec['cases']
    need(part is None or type(part) is str and part in cases,'Requested optimization case is absent.')
    output={}
    for k in PARTS:
        if k not in cases or part is not None and k!=part:
            continue
        data=cases[k]
        need(type(data) is dict,'Optimization cases must be inline data objects.')
        need(k!='prune' or 'output' not in data,'Optimization preview never writes package output.')
        output[k]=importlib.import_module('mossrail_optimize_'+k).run(root.path if k=='prune' else root,data)
    return {'schema':'mossrail.optimization-report/v1','plan_sha256':sha256(raw).hexdigest(),
            'mode':'local-preview','cases':output,'recommendations':recommend(output)}


def recommend(report):
    tips=[]
    def add(case,metric,old,new,why):
        if type(old) is int and type(new) is int and 0<=new<old:
            tips.append({'case':case,'metric':metric,'baseline':old,'optimized':new,'saved':old-new,'action':why})
    if 'render' in report:
        r=report['render']
        add('render','sprite_command_allocations',r['baseline']['command_records_created'],r['optimized']['command_records_reserved'],
            'Reuse the visible instance pool and cull clusters before submission.')
    if 'stream' in report:
        r=report['stream']
        add('stream','workspace_bytes_read',r['baseline']['bytes_read'],r['optimized']['bytes_read'],
            'Pin repeated assets and retain them within the measured cache budget.')
    if 'schedule' in report:
        r=report['schedule']
        add('schedule','physics_integrations',r['baseline']['operations']['integrations'],r['optimized']['operations']['integrations'],
            'Sleep stable grounded bodies; wake immediately on recorded impulses.')
    if 'hlod' in report:
        r=report['hlod']
        add('hlod','raster_work_pixels',r['base_raster_work'],r['optimized_raster_work'],
            'Reuse a cutout proxy for distant repeated groups only when pixels and work checks pass.')
    if 'effects' in report:
        r=report['effects']
        add('effects','live_particle_steps',r['particles']['baseline_live_steps'],r['particles']['optimized_live_steps'],
            'Protect required contact effects and cap secondary emission.')
        add('effects','hud_builds',r['hud']['baseline_compiles'],r['hud']['optimized_compiles'],
            'Reuse compiler output for unchanged HUD state.')
    if 'prune' in report:
        r=report['prune']
        add('prune','compressed_package_bytes',r['before']['bytes'],r['after']['bytes'],
            'Exclude only files outside the reviewed dependency closure; verify the result.')
    return tips
