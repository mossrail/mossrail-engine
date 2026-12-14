"""The external Mossrail CLI and JSON-RPC 2.0 stdio interface."""
import argparse
import errno
import json
import os
from pathlib import Path
import sys

from mossrail_document import Fault, RPC_LIMIT, Workspace, decode, encode, obj

ROOT=Path(__file__).resolve().parents[1]
VERSION='1.0'
OPERATIONS_SCHEMA=ROOT/'schemas/agent-scene-operations.schema.json'
MAX_BATCH=16
METHODS={
    'npc.plan':(('request',),('request',),'read'),
    'npc.apply_action':(('request',),('request',),'read'),
    'mossrail.capabilities':((),(),'read'),
    'scene.inspect':(('path',),('path',),'read'),
    'scene.query':(('path','contains','parent','roots','has','fields','limit','offset','expected_revision'),('path',),'read'),
    'scene.validate':(('path',),('path',),'read'),
    'scene.apply':(('path','expected_revision','operations','actor','dry_run'),('path','expected_revision','operations'),'write'),
    'scene.ecs_plan':(('path','snapshot','expected_revision'),('path','snapshot','expected_revision'),'read'),
    'scene.physics_preview':(('path','expected_revision','probe'),('path','expected_revision','probe'),'read'),
    'scene.diff':(('path','base_revision','expected_revision','contains','kind','fields','limit','offset'),('path','base_revision','expected_revision'),'read'),
    'scene.watch':(('path','after_revision','timeout_ms'),('path','after_revision'),'read'),
    'scene.audit':(('path','expected_revision','limit','offset'),('path','expected_revision'),'read'),
    'scene.history':(('path','limit','offset'),('path',),'read'),
    'scene.revert':(('path','expected_revision','transaction','actor'),('path','expected_revision','transaction'),'write'),
}


def capabilities(write=False, allowed_methods=None):
    return {'protocol':VERSION,'model_required':False,'transport':['cli','jsonrpc-stdio','mcp-stdio-2025-11-25'],
            'session_write_enabled':write,'max_rpc_bytes':RPC_LIMIT,'max_rpc_batch':MAX_BATCH,
            'scene_schema':1,'methods':{
                name:{'parameters':list(keys),'required':list(required),'effect':effect}
                for name,(keys,required,effect) in METHODS.items() if allowed_methods is None or name in allowed_methods},
            'modules':{
                'native_kernel':{'entrypoint':'./mossrail kernel replay','docs':'docs/NUCLEO-NATIVO.md'},
                'foundation':{'entrypoint':'./mossrail foundation verify','docs':'docs/FUNDACAO-AI-NATIVE.md'},
                'architecture':{'entrypoint':'./mossrail architecture verify','docs':'docs/ARQUITETURA-VERIFICAVEL.md'},
                'pixelorama':{'entrypoint':'./mossrail pixelorama import','docs':'docs/PIXELORAMA.md'},
                'governance':{'entrypoint':'./mossrail governance verify','docs':'docs/GOVERNANCA-LOCAL.md'},
                'optimization':{'entrypoint':'./mossrail optimize compare','docs':'docs/OTIMIZACAO-LOCAL.md'},
                'specialized_tools':{'entrypoint':'./mossrail specialized catalog','docs':'docs/FERRAMENTAS-ESPECIALIZADAS.md'},
                'agent_benchmark':{'entrypoint':'./mossrail agent-benchmark cases','docs':'docs/BENCHMARK-AGENTES.md'},
                'platform_routes':{'entrypoint':'./mossrail platforms catalog','docs':'docs/PLATAFORMAS.md'},
                'test_framework':{'entrypoint':'./mossrail test-framework run','docs':'docs/FRAMEWORK-TESTES.md'},
                'genre_starters':{'entrypoint':'./mossrail genres catalog','docs':'docs/TEMPLATES-GENEROS.md'},
                'render3d_visibility':{'entrypoint':'./mossrail render3d visibility','docs':'docs/RENDERIZACAO-3D.md'},
                'render2d':{'entrypoint':'./mossrail render2d render','docs':'docs/RENDERIZACAO-2D.md'},
                'components':{'entrypoint':'./mossrail components run','docs':'docs/COMPONENTES-REUTILIZAVEIS.md'},
                'build_system':{'entrypoint':'./mossrail build-system run','docs':'docs/SISTEMA-DE-BUILD.md'},
                'game_ui':{'entrypoint':'./mossrail game-ui render','docs':'docs/INTERFACE-JOGOS.md'},
                'open_world':{'entrypoint':'./mossrail world-stream run','docs':'docs/MUNDOS-ABERTOS.md'},
                'art_workflow':{'entrypoint':'./mossrail art-workflow sprites','docs':'docs/OFICINA-ARTE-INTEROP.md'},
                'lighting_bake':{'entrypoint':'./mossrail lighting bake','docs':'docs/ILUMINACAO-3D.md'},
                'animation3d_flow':{'entrypoint':'./mossrail animation3d run','docs':'docs/ANIMACAO-3D-FLUXOS.md'},
                'ecs_flow':{'entrypoint':'./mossrail ecs-flow run','docs':'docs/ECS-FLUXOS.md'},
                'vfx_particle_graph':{'entrypoint':'./mossrail vfx run','docs':'docs/PARTICULAS-VFX.md'},
                'arena_gameplay':{'entrypoint':'./mossrail arena run','docs':'docs/ARENA-COMBATE.md'},
                'runtime_profiler':{'entrypoint':'./mossrail profiler capture','docs':'docs/PROFILER-RUNTIME.md'},
                'gameplay_simulation':{'entrypoint':'./mossrail simulate gameplay','docs':'docs/SIMULACAO-GAMEPLAY.md'},
                'material_pipeline':{'entrypoint':'./mossrail material build','docs':'docs/SHADERS-MATERIAIS.md'},
                'controller_course':{'entrypoint':'./mossrail controller run','docs':'docs/CONTROLADORES.md'},
                'asset_build':{'entrypoint':'./mossrail asset-build','docs':'docs/PIPELINE-ASSETS.md'},
                'agent_api':{'entrypoint':'./mossrail api describe','docs':'docs/SDK-AGENTES-LOCAL.md'},
                'agent_docs':{'entrypoint':'./mossrail docs index','docs':'docs/REFERENCIA-AGENTES.md'},
                'ecs':{'entrypoint':'build/engine ecs apply','docs':'docs/ECS.md'},
                'runtime_inspection':{'entrypoint':'build/engine --project PROJECT --headless 1 --ecs 1','docs':'docs/ECS.md'},
                'scene_dependencies':{'entrypoint':'python3 tools/scene_dependencies.py','docs':'docs/SCENE-DEPENDENCIES.md'},
                'native_benchmark':{'entrypoint':'python3 tools/native_benchmark.py --engine build/engine','docs':'docs/NATIVE-BENCHMARK.md'},
                'visual_probe':{'entrypoint':'build/engine --project PROJECT --frames COUNT --visual-frame INDEX --out OUTPUT','docs':'docs/VISUAL-PROBE.md'},
                'scene_bundle_verify':{'entrypoint':'python3 tools/scene_bundle_verify.py','docs':'docs/SCENE-BUNDLE-VERIFY.md'},
                'loot_balance':{'entrypoint':'python3 tools/loot_balance.py','docs':'docs/LOOT-BALANCE.md'},
                'scene_bundle':{'entrypoint':'python3 tools/scene_bundle.py','docs':'docs/SCENE-BUNDLE.md'},
                'art_direction':{'entrypoint':'./mossrail art-direction render --help','docs':'docs/DIRECAO-ARTISTICA.md'},
                'balance_lab':{'entrypoint':'./mossrail balance run','docs':'docs/LAB-BALANCEAMENTO.md'},
                'game_design':{'entrypoint':'./mossrail design analyze --spec FILE --seed SEED --trials N','docs':'docs/GAME-DESIGN.md'},
                'production_metrics':{'entrypoint':'./mossrail metrics report --events FILE','docs':'docs/METRICAS-DE-PRODUCAO.md'},
                'portable_narrative':{'entrypoint':'python3 tools/portable_runtime/package_narrative.py --help','docs':'docs/MISSOES-NARRATIVA-PORTATIL.md'},
                'cli_operations':{'entrypoint':'./mossrail tool list','docs':'docs/CLI-OPERACOES.md'},
                'spatial_audio_mix':{'entrypoint':'python3 tools/mossrail_audio_mix.py --help','docs':'docs/MIXAGEM-ESPACIAL.md'},
                'anchored_world':{'entrypoint':'python3 tools/mossrail_anchored_world.py --help','docs':'docs/MUNDOS-ADITIVOS.md'},
                'world_navigation':{'entrypoint':'python3 tools/mossrail_navigation_world.py --help','docs':'docs/NAVEGACAO-MUNDOS.md'},
                'physics_2d_extensions':{'entrypoint':'build/engine rigid-shape-2d --help','docs':'docs/FISICA-2D-EXTENSOES.md'},
                'camera_director':{'entrypoint':'python3 tools/mossrail_camera.py --help','docs':'docs/CAMERAS-DE-GAMEPLAY.md'},
                'versioned_persistence':{'entrypoint':'python3 tools/mossrail_save.py --help','docs':'docs/PERSISTENCIA-VERSIONADA.md'},
                'portable_playtest':{'entrypoint':'python3 tools/portable_runtime/package_playtest.py --help','docs':'docs/PLAYTEST-PORTATIL.md'},
                'playtest_metrics':{'entrypoint':'python3 tools/playtest_metrics.py','docs':'docs/PLAYTEST-METRICS.md'},
                'replay_compare':{'entrypoint':'python3 tools/replay_compare.py','docs':'docs/REPLAY-COMPARE.md'},
                'asset_inventory':{'entrypoint':'python3 tools/asset_inventory.py','docs':'docs/MOSSRAIL-ASSET-INVENTORY.md'},
                'visual_feedback':{'entrypoint':'./mossrail feedback --help','docs':'docs/FEEDBACK-VISUAL.md'},
                'diagnostics':{'entrypoint':'./mossrail diagnostics report --help','docs':'docs/DIAGNOSTICO-ESTRUTURADO.md'},
                'production_cycle':{'entrypoint':'./mossrail cycle review --help','docs':'docs/CICLO-DE-PRODUCAO.md'},
                'procedural_world':{'entrypoint':'./mossrail procedural generate --help','docs':'docs/GERACAO-PROCEDURAL.md'},
                'agent_monitor':{'entrypoint':'./mossrail monitor status --help','docs':'docs/MONITORAMENTO-AGENTES.md'},
                'gameplay_validation':{'entrypoint':'./mossrail gameplay validate --help','docs':'docs/VALIDACAO-GAMEPLAY.md'},
                'gameplay_framework':{'entrypoint':'build/engine gameplay-framework --help','docs':'docs/GAMEPLAY-FRAMEWORK-NATIVO.md'},
                'animation_2d':{'entrypoint':'build/engine animation-2d --help','docs':'docs/ANIMACAO-2D-NATIVA.md'},
                'gameplay_check':{'entrypoint':'python3 tools/gameplay_check.py','docs':'docs/GAMEPLAY-CHECK.md'},
                'combat_rules':{'entrypoint':'python3 tools/combat_rules.py','docs':'docs/COMBAT-RULES.md'},
                'acceptance_evidence':{'entrypoint':'python3 tools/mossrail_acceptance_evidence.py','docs':'docs/mossrail_acceptance_evidence.md'},
                'game_inventory':{'entrypoint':'node tools/game-inventory-cli.cjs','docs':'docs/GAME-INVENTORY.md'},
                'quest_inventory_bridge':{'entrypoint':'tools/gameplay-quest-inventory.js','docs':'docs/GAMEPLAY-QUEST-INVENTORY.md'},
                'native_localization':{'entrypoint':'build/engine localization --help','docs':'docs/localization_native.md'},
                'quest_graph':{'entrypoint':'node tools/quest-run.cjs','docs':'docs/QUEST-GRAPH.md'},
                'native_checkpoints':{'entrypoint':'build/engine --project PROJECT --headless 1 --save-root DIR --save-slot NAME','docs':'docs/PERSISTENCIA-NATIVA.md'},
                'production':{'entrypoint':'python3 tools/mossrail_production.py --plan PLAN status','docs':'docs/PRODUCTION.md'},
                'engine_layout':{'entrypoint':'./scripts/check-engine-layout --namespace runtime','docs':'docs/ENGINE-LAYOUT.md'},
                'project_kit':{'entrypoint':'./mossrail --workspace PROJECT project check --strict','docs':'docs/PROJECT-KIT.md'},
                'level_blockout':{'entrypoint':'./mossrail level blockout --help','docs':'docs/LEVEL-BLOCKOUT.md'},
                'level_check':{'entrypoint':'./mossrail level check --project PATH','docs':'docs/LEVEL-DESIGN-CHECK.md'},
                'portable_accessibility':{'entrypoint':'python3 tools/portable_runtime/package_accessibility.py --help','docs':'docs/ACESSIBILIDADE-PORTATIL.md'},
                'portable_localization':{'entrypoint':'python3 tools/portable_runtime/package_localization.py --help','docs':'docs/LOCALIZACAO-PORTATIL.md'},
                'cinematic':{'entrypoint':'./mossrail cinematic render --help','docs':'docs/SEQUENCIADOR-CINEMATICO.md'},
                'visual_profiles':{'entrypoint':'./mossrail visual-script profile --help','docs':'docs/PERFIS-VISUAIS.md'},
                'visual_script':{'entrypoint':'./mossrail visual-script inspect GRAPH','docs':'docs/VISUAL-SCRIPT.md'},
                'visual_script_web':{'entrypoint':'python3 tools/portable_runtime/package_visual_script.py','docs':'docs/VISUAL-SCRIPT-WEB.md'},
                'quest_inventory_portable':{'entrypoint':'python3 tools/mossrail_gameplay_portable.py','docs':'docs/PORTABLE-GAMEPLAY-BRIDGE.md'},
                'native_visual_graph':{'entrypoint':'build/engine --project PROJECT --visual-graph GRAPH','docs':'docs/VISUAL-GRAPH-NATIVE.md'},
                'mission_softlock_search':{'entrypoint':'./mossrail level check --project PATH --rules RULES','docs':'docs/LEVEL-DESIGN-CHECK.md'},
                'replay_capsule':{'entrypoint':'./mossrail replay capture --help','docs':'docs/REPLAY-CAPSULE.md'},
                'replay_tools':{'entrypoint':'./mossrail replay --help','docs':'docs/REPLAY-WORKFLOW.md'},
                'release_readiness':{'entrypoint':'python3 tools/mossrail_release_readiness.py --require-complete','docs':'docs/RELEASE-READINESS.md'},
                'editor_workbench':{'entrypoint':'make test-editor-workbench PORTABLE_BUILD=DIR','docs':'docs/EDITOR-INTERFACE.md'},
                'visual_quality':{'entrypoint':'make test-visual-quality PORTABLE_BUILD=DIR','docs':'docs/VISUAL-QUALITY.md'},
                'visual_diff':{'entrypoint':'python3 tools/mossrail_visual_diff.py --help','docs':'docs/VISUAL-DIFF.md'},
                'art_check':{'entrypoint':'python3 tools/mossrail_art_check.py --root PROJECT --manifest MANIFEST','docs':'docs/ART-CONSISTENCY.md'},
                'context':{'entrypoint':'./mossrail context --help','docs':'docs/CONTEXTO-AGENTES.md'},
                'semantic_index':{'entrypoint':'./mossrail context semantic --help','docs':'docs/CONTEXTO-SEMANTICO.md'},
                'project_index':{'entrypoint':'python3 tools/mossrail_project_index.py','docs':'docs/mossrail_project_index.md'},
                'npc_simulation':{'entrypoint':'./mossrail npc simulate --help','docs':'docs/IA-GAMEPLAY.md'},
                'npc_goap':{'entrypoint':'./mossrail npc plan','docs':'docs/GAME-GOAP.md'},
                'scene_capture':{'entrypoint':'build/engine scene-visual render','docs':'SCENE-VISUAL.md'}},
            'docs':'docs/AGENT-SURFACE.md','transaction_schema':'schemas/agent-scene-operations.schema.json'}


def dispatch(workspace,method,params):
    allowed,required,_=METHODS[method]
    args=obj(params,allowed,required)
    managed=getattr(workspace,'managed_session',None)
    if managed is not None:
        args,before_commit=managed.authorize(method,args,not workspace.read_only)
        if before_commit is not None: args={**args,'_before_commit':before_commit}
    if method=='mossrail.capabilities':
        result=capabilities(not workspace.read_only,managed.methods() if managed else None)
        if workspace.native_pin is not None:
            result['native_isolation']='pinned-linux-no-fallback'
        if getattr(workspace,'native_budget',None) is not None:
            result['host_runtime_budget']='cooperative-linux-v1'
        return result
    if method in ('npc.plan','npc.apply_action'):
        from game_goap import execute,GoapError,INPUT_LIMIT
        request=args['request']
        if len(encode(request))>INPUT_LIMIT:
            raise Fault('GOAP_SIZE','Request exceeds 256 KiB.')
        try:return execute('plan' if method=='npc.plan' else 'apply',request)
        except GoapError as e:
            d=e.data
            raise Fault(d['code'],d['message'],**{k:v for k,v in d.items() if k not in ('code','message')}) from e
    if method=='scene.validate':
        r=workspace.inspect(**args)
        return {'schema':1,'path':r['path'],'revision':r['revision'],'valid':True,
                'checks':['native_scene_graph','native_collider2d','sprite_and_track_references'],'diagnostics':[]}
    name=method.split('.',1)[1]
    return getattr(workspace,name)(**args)


def fault(e):
    if isinstance(e,Fault): return e.data
    if isinstance(e,OSError):
        code='MR_PATH' if e.errno in (errno.ELOOP,errno.ENOTDIR,errno.EISDIR) else 'MR_IO'
        return {'code':code,'severity':'error','message':e.strerror or 'Workspace I/O failed.'}
    if isinstance(e,(UnicodeError,RecursionError,ValueError,TypeError)):
        return {'code':'MR_ARGUMENT','severity':'error','message':'Invalid data or argument.'}
    return {'code':'MR_INTERNAL','severity':'error','message':'Unexpected internal error.'}


def error(id,number,msg,data=None):
    e={'code':number,'message':msg}
    if data is not None:e['data']=data
    return {'jsonrpc':'2.0','id':id,'error':e}


def rpc_entry(w,request):
    if not isinstance(request,dict) or request.get('jsonrpc')!='2.0' or not isinstance(request.get('method'),str):
        return error(None,-32600,'Invalid Request')
    has_id='id' in request
    id=request.get('id')
    if id is not None and (type(id) not in (str,int,float) or isinstance(id,str) and (len(id)>128 or any(0xd800<=ord(c)<=0xdfff for c in id))):
        return error(None,-32600,'Invalid Request')
    method=request['method']
    if not has_id:
        # No notification ever causes a persistent edit.
        return None
    if method not in METHODS:
        return error(id,-32601,'Method not found')
    try:
        return {'jsonrpc':'2.0','id':id,'result':dispatch(w,method,request.get('params',{}))}
    except Exception as e:
        d=fault(e)
        n=-32602 if d['code'] in ('MR_ARGUMENT','MR_PATH','MR_FIELDS','MR_REVISION') else -32001
        if d['code']=='MR_INTERNAL': n=-32603
        return error(id,n,d['message'],d)


def loop(workspace,inp,out,adapter=None):
    budget=getattr(workspace,'native_budget',None)

    def send(result):
        raw=encode(result)
        if budget is not None:
            budget.response(len(raw))
        out.write(raw)
        out.flush()

    while True:
        line=inp.readline(RPC_LIMIT+1)
        if not line:
            break
        try:
            if budget is not None:
                budget.frame(len(line))
            if len(line)>RPC_LIMIT:
                send(error(None,-32002,'Request exceeds byte limit'))
                if not line.endswith(b'\n'):
                    # Never resync mid-payload or wait for an oversized frame.
                    return 2
                continue
            try:
                message=decode(line)
            except Fault:
                send(error(None,-32700,'Parse error'))
                continue
            if isinstance(message,list):
                if adapter is not None or not (1<=len(message)<=MAX_BATCH):
                    result=error(None,-32600,'Invalid or oversized batch')
                else:
                    rows=[rpc_entry(workspace,x) for x in message]
                    result=[r for r in rows if r is not None] or None
            else:
                result=adapter.entry(message) if adapter is not None else rpc_entry(workspace,message)
            if result is not None:
                send(result)
        except Fault as exc:
            if exc.data['code'] not in ('MR_BUDGET_FRAMES','MR_BUDGET_INPUT','MR_BUDGET_OUTPUT'):
                raise
            # At most one fixed terminal diagnostic outside the wire budget.
            out.write(encode(error(None,-32002,exc.data['message'],exc.data)))
            out.flush()
            return 2
    return 0


class Parser(argparse.ArgumentParser):
    def error(self,msg):
        raise Fault('MR_ARGUMENT',msg[:350])


def parse(argv):
    p=Parser(prog='mossrail',description='Mossrail AI-native scene interface; offline, model agnostic.')
    p.add_argument('--workspace',default='.',help='Only this project is accessible to the session')
    p.add_argument('--access-policy',help='Absolute, host-owned access policy outside the workspace; stdio only')
    p.add_argument('--project-id',help='Trusted project ID of a managed stdio session')
    p.add_argument('--session-actor',help='Trusted actor of a managed stdio session')
    p.add_argument('--approval-inbox',help='External private approval inbox for managed stdio only')
    p.add_argument('--approval-key',help='External owner-only raw key for managed approvals, never the key itself')
    p.add_argument('--engine-sha256',help='Host SHA-256 pin: require native Linux isolation in managed stdio')
    p.add_argument('--engine',help='Trusted local Mossrail native executable')
    p.add_argument('--isolated-budget',help='Private host slot directory for pinned managed Linux RPC/MCP')
    cmds=p.add_subparsers(dest='command',required=True)
    cmds.add_parser('capabilities',help='Machine-readable discovery')
    p.add_argument('--version',action='version',version='Mossrail agent CLI '+VERSION)
    native_kernel=cmds.add_parser('kernel',help='Drive the native lifecycle and time scheduler offline')
    kr=native_kernel.add_subparsers(dest='sub',required=True)
    kplay=kr.add_parser('replay',help='Run a native project with a typed time schedule')
    kplay.add_argument('--project',required=True)
    kplay.add_argument('--schedule',required=True)
    kplay.add_argument('--input',dest='controls',required=True)
    foundation=cmds.add_parser('foundation',help='Verify provider-free project and engine fundamentals')
    fsub=foundation.add_subparsers(dest='sub',required=True)
    fv=fsub.add_parser('verify',help='Run typed local foundation acceptance cases')
    fv.add_argument('--plan',required=True,help='Workspace-relative typed JSON')
    fv.add_argument('--part',choices=('interfaces','compat','custody','parallel','budget','build','baseline'))
    arch=cmds.add_parser('architecture',help='Run scoped production architecture contracts')
    asub=arch.add_subparsers(dest='sub',required=True)
    verify=asub.add_parser('verify',help='Run a typed local architecture verification plan')
    verify.add_argument('--plan',required=True,help='Workspace-relative typed JSON')
    verify.add_argument('--part',choices=('visual','contracts','inspection','transactions','runtime','build','release'))
    pixelorama=cmds.add_parser('pixelorama',help='Inspect exported Pixelorama RGBA spritesheets')
    pixsub=pixelorama.add_subparsers(dest='sub',required=True)
    piximport=pixsub.add_parser('import',help='Validate a PNG and optional sidecar and emit a pinned atlas')
    piximport.add_argument('--plan',required=True,help='Workspace-relative typed JSON')
    govern=cmds.add_parser('governance',help='Validate read-only local governance evidence')
    gsub=govern.add_subparsers(dest='sub',required=True)
    gverify=gsub.add_parser('verify',help='Evaluate an explicit defensive governance plan')
    gverify.add_argument('--plan',required=True,help='Workspace-relative typed JSON')
    gverify.add_argument('--part',choices=('access','import','storage','limits','concurrency','recovery','attestation'))
    optimize=cmds.add_parser('optimize',help='Measure explicit local before/after optimization flows')
    osc=optimize.add_subparsers(dest='sub',required=True)
    ocomp=osc.add_parser('compare',help='Run a bounded optimization comparison plan')
    ocomp.add_argument('--plan',required=True,help='Workspace-relative typed JSON')
    ocomp.add_argument('--part',choices=('render','stream','media','geometry','schedule','quality','effects','hlod','precompile','prune'))
    specialized=cmds.add_parser('specialized',help='Inspect and preview specialized editor tools')
    sp=specialized.add_subparsers(dest='sub',required=True)
    sp.add_parser('catalog',help='List installed contracts with job examples')
    sr=sp.add_parser('run',help='Execute a registered specialized preview')
    sr.add_argument('tool')
    group=sr.add_mutually_exclusive_group(required=True)
    group.add_argument('--job',dest='job_path',help='Workspace-relative tool job JSON')
    group.add_argument('--sample',dest='use_sample',action='store_true')
    sr.add_argument('--raw',dest='raw_output',action='store_true',help='Return the verified backend output directly')
    render2d=cmds.add_parser('render2d',help='Render bounded 2D scenes offline')
    r2sub=render2d.add_subparsers(dest='sub',required=True)
    r2frame=r2sub.add_parser('render',help='Render a deterministic RGBA frame')
    r2frame.add_argument('--scene',required=True,help='Workspace-relative render scene JSON')
    r2frame.add_argument('--tick',type=int,default=0)
    r2frame.add_argument('--format',choices=('json','png'),default='json')
    render3d=cmds.add_parser('render3d',help='Operate the headless 3D render pipeline')
    r3sub=render3d.add_subparsers(dest='sub',required=True)
    r3visibility=r3sub.add_parser('visibility',help='Dispatch visibility and draw existing maquette instances')
    r3visibility.add_argument('--job',required=True,dest='job_path',help='Workspace-relative visibility job JSON')
    present=r3sub.add_parser('present',help='Render and compose headless camera views')
    present.add_argument('--job',required=True,dest='job_path',help='Workspace-relative presentation job JSON')
    present.add_argument('--format',choices=('json','png'),default='json')
    post=r3sub.add_parser('post',help='Composite projected decals, optical layers and volumes')
    post.add_argument('--job',required=True,dest='job_path',help='Workspace-relative effects job JSON')
    post.add_argument('--format',choices=('json','png'),default='json')
    displays=r3sub.add_parser('displays',help='Route camera views to independent monitor targets')
    displays.add_argument('--job',required=True,dest='job_path',help='Workspace-relative monitor layout JSON')
    displays.add_argument('--format',choices=('json','zip'),default='json')
    displays.add_argument('--desktop-preflight',action='store_true')
    show=displays.add_mutually_exclusive_group()
    show.add_argument('--show-seconds',type=float)
    show.add_argument('--sdl-dummy',action='store_true',help='Verify through SDL without opening desktop windows')
    displays.add_argument('--display-index',action='append',default=[],metavar='TARGET=INDEX')
    genres=cmds.add_parser('genres',help='Catalog, scaffold and run distinct genre starters')
    gp=genres.add_subparsers(dest='sub',required=True)
    gp.add_parser('catalog',help='List named genre starters and their actions')
    for kind in ('demo','run','scaffold'):
        mode=gp.add_parser(kind)
        mode.add_argument('slug')
        mode.add_argument('--seed',default=73,type=int)
        if kind=='run':
            mode.add_argument('--script',required=True)
            mode.add_argument('--saved',help='Workspace-relative checkpoint JSON')
        elif kind=='scaffold':
            mode.add_argument('--directory',required=True)
    qa=cmds.add_parser('test-framework',help='Run one integrated QA scenario')
    qsub=qa.add_subparsers(dest='sub',required=True)
    qsub.add_parser('catalog',help='List the fixed QA groups and their scope')
    qrun=qsub.add_parser('run',help='Run the QA scenario on the current host')
    qrun.add_argument('--require-device',action='store_true',help='Exit 3 unless physical device proof exists')
    qdev=qsub.add_parser('device',help='Verify independently recorded evidence on a chosen local USB device')
    for key in ('adb','adb-sha256','serial','receipt','receipt-sha256','artifact','instrumentation-sha256'):
        qdev.add_argument('--'+key,required=True)
    qdev.add_argument('--authorize-usb',action='store_true',required=True)

    platforms=cmds.add_parser('platforms',help='Inspect engine platform routes and create pinned export handoffs')
    pf=platforms.add_subparsers(dest='sub',required=True)
    pf.add_parser('catalog')
    pf.add_parser('probe')
    win=pf.add_parser('desktop')
    win.add_argument('--spec',required=True)
    win.add_argument('--out')
    web=pf.add_parser('web')
    web.add_argument('--base',required=True)
    web.add_argument('--out',required=True)
    web.add_argument('--force-canvas',action='store_true')
    apple=pf.add_parser('apple')
    apple.add_argument('--base',required=True)
    apple.add_argument('--out',required=True)
    apple.add_argument('--appid',default='online.mossrail.game')
    apk=pf.add_parser('inspect-android')
    for key in ('apk','sdk','package'):
        apk.add_argument('--'+key,required=True)
    xr=pf.add_parser('xr')
    xr.add_argument('--snapshot',required=True)
    benchmark=cmds.add_parser('agent-benchmark',help='Plan or reproduce an offline fair-comparison benchmark')
    bsub=benchmark.add_subparsers(dest='sub',required=True)
    bsub.add_parser('cases')
    bsub.add_parser('baseline')
    bp=bsub.add_parser('plan')
    for key in ('scenario','agent','model'):
        bp.add_argument('--'+key,required=True)
    for key in ('wall-ms','tokens','api-calls'):
        bp.add_argument('--'+key,type=int,required=True)
    bc=bsub.add_parser('compare')
    bc.add_argument('--plan',required=True,dest='plan_path')
    bc.add_argument('--receipt',action='append',default=[],dest='receipts')
    components=cmds.add_parser('components',help='Run optional reusable data-driven gameplay components')
    component_sub=components.add_subparsers(dest='sub',required=True)
    component_catalog=component_sub.add_parser('catalog',help='Inspect shipped and optional component contracts')
    component_catalog.add_argument('--plan',help='Optional component definitions plan')
    component_run=component_sub.add_parser('run',help='Apply ordered atomic component commands')
    component_run.add_argument('--plan',required=True,help='Workspace-relative component plan JSON')
    component_run.add_argument('--restore',dest='restore_file',help='Workspace-relative component checkpoint')
    component_run.add_argument('--format',choices=('json','checkpoint'),default='json',metavar='FORMAT')
    component_run.add_argument('--local-transport',action='store_true',help='Exchange declared peer frames over a private Unix socket pair')
    component_run.add_argument('--native-check',action='store_true',help='Use the fixed native runtime telemetry binding')
    buildsys=cmds.add_parser('build-system',help='Plan, build and verify actual local artifacts')
    builds=buildsys.add_subparsers(dest='sub',required=True)
    for name in ('plan','run'):
        mode=builds.add_parser(name)
        mode.add_argument('--profile',choices=('development','debug','release','profiling','server','headless'),default='development',metavar='PROFILE')
        mode.add_argument('--toolchain',choices=('native','linux-cross'),default='native',metavar='TOOLCHAIN')
        mode.add_argument('--arch',help='Target machine; mandatory for cross toolchains')
        mode.add_argument('--jobs',type=int,default=1)
        mode.add_argument('--target',choices=('engine','probe'),default='engine',metavar='TARGET')
        if name=='run':
            mode.add_argument('--mode',choices=('incremental','full'),default='incremental',metavar='MODE')
            mode.add_argument('--cache',default='build-managed',help='Trusted private workspace-relative cache directory')
    for name,args in (
        ('inspect',('file',)),('split-debug',('file','output','debug')),
        ('compare',('left','right')),('package',('plan','private-key')),('verify',('file','public-key'))):
        mode=builds.add_parser(name)
        for arg in args:mode.add_argument('--'+arg,required=True,help='Workspace-relative path')
    game_ui=cmds.add_parser('game-ui',help='Compile inspectable offline game interfaces')
    game_ui_sub=game_ui.add_subparsers(dest='sub',required=True)
    for ui_mode in ('render','inspect'):
        game_cmd=game_ui_sub.add_parser(ui_mode)
        game_cmd.add_argument('--scene',required=True,help='Workspace-relative UI scene JSON')
    world=cmds.add_parser('world-stream',help='Stream deterministic terrain regions and edits')
    world_sub=world.add_subparsers(dest='sub',required=True)
    world_run=world_sub.add_parser('run',help='Load bounded regions, LOD and environment data')
    world_run.add_argument('--plan',required=True,help='Workspace-relative open-world plan')
    world_run.add_argument('--restore',help='Workspace-relative sparse region checkpoint')
    world_run.add_argument('--format',choices=('json','checkpoint'),default='json',metavar='FORMAT')
    art_workflow=cmds.add_parser('art-workflow',help='Exchange source pixels and technical geometry')
    art_workflow_sub=art_workflow.add_subparsers(dest='sub',required=True)
    spr=art_workflow_sub.add_parser('sprites',help='Slice, pack and verify pinned RGBA pixels')
    spr.add_argument('--sheet',required=True)
    spr.add_argument('--plan',required=True)
    spr.add_argument('--format',choices=('json','png','aseprite','ora'),default='json',metavar='FORMAT')
    ora=art_workflow_sub.add_parser('inspect-ora',help='Verify and inspect an OpenRaster stack')
    ora.add_argument('--file',required=True)
    ora.add_argument('--layer',help='Emit an unambiguous layer PNG by name')
    ase=art_workflow_sub.add_parser('inspect-aseprite',help='Validate an Aseprite atlas rectangle index')
    ase.add_argument('--file',required=True)
    ase.add_argument('--sheet',required=True)
    art_mesh=art_workflow_sub.add_parser('mesh',help='Run a fixed trusted background Blender geometry workflow')
    art_mesh.add_argument('--recipe',required=True)
    art_mesh.add_argument('--texture',help='Use existing PNG texels in the sample bake')
    art_mesh.add_argument('--lightmap',help='Use existing numeric light probes in the sample bake')
    light=cmds.add_parser('lighting',help='Evaluate direct and indirect 3D lighting probes')
    light_sub=light.add_subparsers(dest='sub',required=True)
    light_bake=light_sub.add_parser('bake',help='Bake a bounded local lighting scene')
    light_bake.add_argument('--scene',required=True,help='Workspace-relative lighting scene')
    light_bake.add_argument('--format',choices=('json','lightmap'),default='json',metavar='FORMAT')
    anim3d=cmds.add_parser('animation3d',help='Run the native 3D animation graph pipeline')
    anim3d_sub=anim3d.add_subparsers(dest='sub',required=True)
    anim3d_run=anim3d_sub.add_parser('run',help='Sample blends, IK, native skinning and portable frames')
    anim3d_run.add_argument('--plan',required=True,help='Workspace-relative animation plan')
    anim3d_import=anim3d_sub.add_parser('import-samples',help='Import an authored motion-capture TRS take')
    anim3d_import.add_argument('--motion',required=True,help='Workspace-relative sampled joint take')
    anim3d_stream=anim3d_sub.add_parser('stream-read',help='Verify and decode a frame range')
    anim3d_stream.add_argument('--file',required=True,help='Workspace-relative stream or full animation report')
    anim3d_stream.add_argument('--first',type=int,default=0)
    anim3d_stream.add_argument('--count',type=int)
    ecs_flow=cmds.add_parser('ecs-flow',help='Schedule native ECS command buffers and check replica deltas')
    ecs_flow_sub=ecs_flow.add_subparsers(dest='sub',required=True)
    ecs_flow_run=ecs_flow_sub.add_parser('run',help='Run a deterministic ECS system plan')
    ecs_flow_run.add_argument('--plan',required=True,help='Workspace-relative ECS flow plan')
    vfx=cmds.add_parser('vfx',help='Run an offline particle effects graph')
    vfx_sub=vfx.add_subparsers(dest='sub',required=True)
    vfx_run=vfx_sub.add_parser('run',help='Simulate particles, trail and light metadata')
    vfx_run.add_argument('--graph',required=True,help='Workspace-relative particle graph')
    vfx_run.add_argument('--track',help='Workspace-relative replay or arena feedback event track')
    vfx_run.add_argument('--gpu',action='store_true',help='Compare eligible steps using Mesa software compute')
    vfx_preset=vfx_sub.add_parser('preset',help='Export editable emitter parameters')
    vfx_preset.add_argument('name',metavar='NAME')
    arena=cmds.add_parser('arena',help='Run an offline game-fantasy combat scenario')
    arena_sub=arena.add_subparsers(dest='sub',required=True)
    arena_run=arena_sub.add_parser('run',help='Simulate game rules and export verified combat receipts')
    arena_run.add_argument('--scenario',required=True,help='Workspace-relative versioned arena scenario')
    arena_run.add_argument('--format',choices=('json','feedback-track'),default='json',metavar='FORMAT')
    profiler=cmds.add_parser('profiler',help='Capture and compare measured native runtime costs')
    profiler_sub=profiler.add_subparsers(dest='sub',required=True)
    profiler_capture=profiler_sub.add_parser('capture',help='Measure frames and export trace or folded scopes')
    profiler_capture.add_argument('--project',required=True,help='Workspace-relative sealed Project Kit directory')
    profiler_capture.add_argument('--input',required=True,help='Workspace-relative native input protocol file')
    profiler_capture.add_argument('--frames',type=int,default=120)
    profiler_capture.add_argument('--mode',choices=('headless','offscreen'),default='headless',metavar='MODE')
    profiler_capture.add_argument('--gpu',action='store_true',help='Run an independent Mesa software timer probe')
    profiler_capture.add_argument('--format',choices=('json','chrome','folded'),default='json',metavar='FORMAT')
    profiler_capture.add_argument('--baseline',help='Comparable earlier profiler JSON report')
    profiler_capture.add_argument('--max-p95-ns',type=int)
    profiler_capture.add_argument('--max-regression-ppm',type=int)
    simulation=cmds.add_parser('simulate',help='Execute bounded native gameplay simulation')
    simulation_sub=simulation.add_subparsers(dest='sub',required=True)
    simulate_gameplay=simulation_sub.add_parser('gameplay',help='Run replay lanes with virtual input and checkpoint verification')
    simulate_gameplay.add_argument('--plan',required=True,help='Workspace-relative simulation plan')
    simulate_gameplay.add_argument('--project',required=True,help='Workspace-relative sealed Project Kit directory')
    materials=cmds.add_parser('material',help='Compile and preview a declarative material')
    material_sub=materials.add_subparsers(dest='sub',required=True)
    material_build=material_sub.add_parser('build',help='Build GLES/desktop shader graphs and test source reload')
    material_build.add_argument('--recipe',required=True,help='Workspace-relative v1 graph material recipe')
    material_build.add_argument('--reload',action='append',default=[],help='Candidate recipe, applied in order')
    material_build.add_argument('--source',choices=('gles-vertex','gles-fragment','desktop-vertex','desktop-fragment'),
                                metavar='STAGE',help='Export one active GLSL source')
    controllers=cmds.add_parser('controller',help='Run a deterministic character controller course')
    controller_sub=controllers.add_subparsers(dest='sub',required=True)
    controller_run=controller_sub.add_parser('run',help='Simulate integer 2D/3D movement and export contacts')
    controller_run.add_argument('--course',required=True,help='Workspace-relative versioned controller course')
    asset_build=cmds.add_parser('asset-build',help='Import and reimport a pinned offline asset plan')
    asset_build.add_argument('--plan',required=True,help='Workspace-relative JSON import plan')
    asset_build.add_argument('--cache',required=True,help='Workspace-relative private cache')
    asset_build.add_argument('--emit',help='Emit one declared asset derivative by ID')
    asset_build.add_argument('--artifact',help='Derivative suffix, e.g. thumb.png')
    balance=cmds.add_parser('balance',help='Run a bounded deterministic balance experiment')
    balance_sub=balance.add_subparsers(dest='sub',required=True)
    balance_run=balance_sub.add_parser('run',help='Compare combat, progression, loot, economy and craft')
    balance_run.add_argument('--spec',required=True,help='Workspace-relative baseline balance table')
    balance_run.add_argument('--candidate',help='Workspace-relative paired candidate balance table')
    balance_run.add_argument('--seed',type=int,default=42,help='Shared RNG seed')
    balance_run.add_argument('--trials',type=int,default=128,help='Trajectories per strategy')
    balance_run.add_argument('--format',choices=('json','csv'),default='json',metavar='FORMAT')
    balance_run.add_argument('--require-pass',action='store_true',help='Exit 3 if the selected configuration fails a gate')
    api=cmds.add_parser('api',help='Discover and serve the local agent API')
    api_sub=api.add_subparsers(dest='sub',required=True)
    api_sub.add_parser('describe',help='Print versioned agent API contracts')
    serve_api=api_sub.add_parser('serve',help='Serve scoped JSON-RPC over a private Linux UNIX socket',allow_abbrev=False)
    serve_api.add_argument('--socket',required=True,help='Socket path inside a private existing directory')
    fd_api=api_sub.add_parser('session-fd',help='Use one host-provided connected Linux UNIX stream',allow_abbrev=False)
    fd_api.add_argument('--fd',type=int,required=True,help='Inherited connected socket descriptor numbered 3 or higher')
    for api_transport in (serve_api,fd_api):
        api_transport.add_argument('--method',action='append',help='Exact exposed method; repeat to build the allowlist')
        api_transport.add_argument('--actor',help='Fixed author label, required to enable writes')
        api_transport.add_argument('--allow-write',action='store_true',help='Enable explicitly listed scene write methods')
    tool=cmds.add_parser('tool',help='Discover and run typed local tool capabilities')
    tool_sub=tool.add_subparsers(dest='sub',required=True)
    tool_sub.add_parser('list',help='List available tools and delegated official entrypoints')
    tool_schema=tool_sub.add_parser('schema',help='Show a tool input contract')
    tool_schema.add_argument('name')
    run_tool=tool_sub.add_parser('run',help='Run a read-only tool with a typed JSON request')
    run_tool.add_argument('name')
    run_tool.add_argument('--request',required=True,help='Workspace-relative JSON input')
    batch=cmds.add_parser('batch',help='Validate and run a bounded local transaction plan')
    batch.add_argument('--plan',required=True,help='Workspace-relative JSON plan v1')
    mode=batch.add_mutually_exclusive_group()
    mode.add_argument('--dry-run',action='store_true',help='Preview the proposed terminal transaction without writing')
    mode.add_argument('--apply',action='store_true',help='Allow one final revision-checked scene transaction')
    batch.add_argument('--timeout-ms',type=int,default=5000,help='Deadline checked between steps')
    batch.add_argument('--cancel-file',help='Workspace-relative stop marker checked between steps')
    batch.add_argument('--format',choices=('json','jsonl','text'),default='json')
    verbosity=batch.add_mutually_exclusive_group()
    verbosity.add_argument('--quiet',action='store_true',help='Emit only a batch summary')
    verbosity.add_argument('--verbose',action='store_true',help='Include diagnostic codes in text output')
    completion=cmds.add_parser('completion',help='Print a local shell completion script without running a tool')
    completion.add_argument('shell',choices=('bash','zsh'),metavar='SHELL',help='Choose bash or zsh')
    collaboration=cmds.add_parser('collab',help='Local collaboration review and controlled branch updates')
    collaboration_sub=collaboration.add_subparsers(dest='sub',required=True)
    review=collaboration_sub.add_parser('review',help='Compare selected files to a pinned local Git commit')
    review.add_argument('--commit',required=True)
    review.add_argument('--path',action='append',required=True)
    review.add_argument('--branch',help='Optional direct local branch tip to verify against --commit')
    for action, help_text in (
        ('branch-create','Plan a new local Mossrail branch in a dedicated bare repository'),
        ('branch-advance','Plan a fast-forward of a Mossrail branch from its exact current tip'),
    ):
        branch=collaboration_sub.add_parser(action,help=help_text,allow_abbrev=False)
        branch.add_argument('--branch',required=True,help='Short name inside refs/heads/mossrail/')
        branch.add_argument('--target',required=True,help='Exact SHA-1 of the verified local target commit')
        branch.add_argument('--operator',required=True,help='Locally declared operator label; not authentication')
        branch.add_argument('--commit',action='store_true',help='Apply the reviewed update; default only previews')
        if action=='branch-advance':
            branch.add_argument('--expected',required=True,help='Full SHA-1 of the branch tip expected at commit')
    approval=collaboration_sub.add_parser('approval',allow_abbrev=False,
            help='Review an exact managed destructive edit and optionally issue one local approval')
    approval.add_argument('--policy',required=True,help='Operator-owned access policy outside the project')
    approval.add_argument('--project-id',dest='approval_project',required=True,help='Trusted project ID')
    approval.add_argument('--actor',required=True,help='Host-selected actor matching the managed session')
    approval.add_argument('--method',required=True,choices=('scene.apply','scene.revert'))
    approval.add_argument('--request',required=True,help='Local JSON parameters, without actor or authority')
    approval.add_argument('--pin',help='Trusted static engine SHA-256 for isolated local validation')
    approval.add_argument('--inbox',help='Private external approval inbox')
    approval.add_argument('--key',help='Private external key file; never pass the key bytes')
    approval.add_argument('--approve-review',help='Explicit exact review SHA-256 to issue the approval')
    approval.add_argument('--ttl',type=int,default=120,help='Lifetime of issued approval, 1–300 seconds')
    for action, description in (
        ('merge-plan','Read-only three-way comparison of explicit paths in a local bare repository'),
        ('merge-verify','Read-only verification of an existing merge candidate and explicit conflict choices'),
        ('merge-promote','Trusted local review and conditional promotion of a fully verified merge candidate'),
    ):
        merge=collaboration_sub.add_parser(action,allow_abbrev=False,help=description)
        merge.add_argument('--branch',required=True,help='Mossrail short branch name')
        merge.add_argument('--base',required=True,help='Exact loose SHA-1 of an explicitly selected common ancestor')
        merge.add_argument('--local',required=True,help='Exact current Mossrail branch tip')
        merge.add_argument('--incoming',required=True,help='Exact loose SHA-1 of incoming commit')
        merge.add_argument('--path',action='append',required=True,help='One explicit project-relative path; repeat to compare')
        if action!='merge-plan':
            merge.add_argument('--plan',required=True,help='Previously reviewed merge plan SHA-256')
            merge.add_argument('--candidate',required=True,help='Exact SHA-1 of the externally built merge candidate')
            merge.add_argument('--resolve',action='append',default=[],help='PATH=local or PATH=incoming for each conflict')
        if action=='merge-verify':
            merge.add_argument('--whole-tree',action='store_true',help='Require an exact result across the bounded, supported whole tree')
        if action=='merge-promote':
            merge.add_argument('--operator',required=True,help='Operator label asserted by a trusted local terminal')
            merge.add_argument('--approve-review',help='Exact SHA-256 of the previously inspected whole-tree promotion review')
            merge.add_argument('--authority',help='External private host grant; requires --journal')
            merge.add_argument('--journal',help='External private transaction directory; requires --authority')
            merge.add_argument('--approval-receipt',help='Detached Ed25519 receipt required by a v2 grant on writes')
    reconcile=collaboration_sub.add_parser('merge-reconcile',allow_abbrev=False,
        help='Observe a managed merge intent and optionally record the outcome without moving the ref')
    reconcile.add_argument('--branch',required=True,help='Exact Mossrail short branch name')
    reconcile.add_argument('--authority',required=True,help='External private host grant')
    reconcile.add_argument('--journal',required=True,help='External private transaction directory')
    reconcile.add_argument('--transaction',required=True,help='Full transaction SHA-256')
    reconcile.add_argument('--record',action='store_true',help='Record an unambiguous observation under lock')
    rollback=collaboration_sub.add_parser('merge-rollback',allow_abbrev=False,
        help='Review and optionally advance to a corrective commit restoring a journaled merge tree')
    rollback.add_argument('--branch',required=True,help='Exact Mossrail short branch name')
    rollback.add_argument('--authority',required=True,help='External private host grant with rollback permission')
    rollback.add_argument('--journal',required=True,help='External private transaction directory')
    rollback.add_argument('--transaction',required=True,help='SHA-256 of the earlier managed merge transaction')
    rollback.add_argument('--corrective',required=True,help='Exact SHA-1 of the prebuilt one-parent corrective commit')
    rollback.add_argument('--approve-review',help='SHA-256 of the freshly inspected rollback review')
    rollback.add_argument('--approval-receipt',help='Detached Ed25519 receipt required by a v2 grant on writes')
    native_check=collaboration_sub.add_parser('native-check',help='Run a pinned read-only native check under Linux isolation')
    native_check.add_argument('--sha256',required=True,help='Expected hash of the trusted static engine')
    native_check.add_argument('--operation',required=True,choices=['version','runtime-check','scene-graph-resolve'])
    native_check.add_argument('--scene',help='Workspace-relative scene for scene-graph-resolve only')

    docs=cmds.add_parser('docs',help='Discover and verify the versioned offline documentation')
    discovery=docs.add_subparsers(dest='sub',required=True)
    discovery.add_parser('index').add_argument('--check',action='store_true')
    cinematic=cmds.add_parser('cinematic',help='Render a deterministic branching authored timeline offline')
    cine=cinematic.add_subparsers(dest='sub',required=True)
    shot=cine.add_parser('render',allow_abbrev=False,help='Render native scene, audio and captions into a new folder')
    shot.add_argument('--sequence',required=True,help='Workspace-relative cinematic v1 JSON')
    shot.add_argument('--choices',help='Workspace-relative explicit replay choices JSON')
    shot.add_argument('--out',help='New output directory for native frames, WAV and SRT')
    shot.add_argument('--skip',action='store_true',help='Validate the branch timeline without creating media')
    feedback=cmds.add_parser('feedback',help='Capture real offscreen visual evidence and technical buffers')
    feedback_sub=feedback.add_subparsers(dest='sub',required=True)
    capture=feedback_sub.add_parser('capture',allow_abbrev=False,help='Capture 2D game frames with metadata and overlays')
    capture.add_argument('--project',required=True,help='Trusted native project entry relative to the workspace')
    capture.add_argument('--input',required=True,help='Workspace-relative native input replay')
    capture.add_argument('--frames',required=True,help='Comma-separated native tick indexes')
    capture.add_argument('--out',required=True,help='New local feedback output directory')
    capture.add_argument('--region',nargs=4,type=int,metavar=('X','Y','W','H'))
    capture.add_argument('--route',help='Workspace-relative route JSON with native world-pixel points')
    capture.add_argument('--reference',help='Workspace-relative PNG compared to the last native frame')
    capture.add_argument('--lighting',action='store_true',help='Compare against the aligned native neutral-lighting render')
    spatial=feedback_sub.add_parser('spatial',allow_abbrev=False,help='Capture actual CPU 3D depth, normals and overdraw')
    spatial.add_argument('--scene',required=True,help='Trusted workspace-relative Space3D world')
    spatial.add_argument('--out',required=True,help='New local debug output directory')
    diagnostics=cmds.add_parser('diagnostics',help='Normalize and compare pinned local diagnostic observations')
    diag=diagnostics.add_subparsers(dest='sub',required=True).add_parser(
        'report',allow_abbrev=False,help='Read, group and compare typed diagnostics')
    diag.add_argument('--manifest',required=True,help='Workspace-relative diagnostic observation manifest')
    diag.add_argument('--require-clean',action='store_true',help='Return exit 3 if an error or warning is present')
    cycle=cmds.add_parser('cycle',help='Review and export a verified local production candidate')
    cycle_sub=cycle.add_subparsers(dest='sub',required=True)
    for action in ('review','export'):
        phase=cycle_sub.add_parser(action,allow_abbrev=False,help='Review a strict local production recipe')
        phase.add_argument('--recipe',required=True,help='Workspace-relative production-cycle v1 JSON')
        if action=='export':
            phase.add_argument('--out',required=True,help='New local archive path')
            phase.add_argument('--approve-sha',required=True,help='Exact reviewed package SHA-256')
    procedural=cmds.add_parser('procedural',help='Generate and validate reproducible procedural worlds')
    proc=procedural.add_subparsers(dest='sub',required=True).add_parser(
        'generate',allow_abbrev=False,help='Create a read-only technical preview from a seeded plan')
    proc.add_argument('--plan',required=True,help='Workspace-relative procedural-world v1 JSON')
    proc.add_argument('--region',nargs=4,type=int,metavar=('X','Y','W','H'),help='Replace one rectangular region only')
    proc.add_argument('--variant',type=int,help='Seed for cells within the selected region')
    proc.add_argument('--require-pass',action='store_true',help='Exit 3 on a violated generated-world constraint')
    monitor=cmds.add_parser('monitor',help='Track bounded local agent sessions and review shared observations')
    monitor_sub=monitor.add_subparsers(dest='sub',required=True)
    for verb,description in (
        ('create','Create one local agent session'),('status','Read the same history in JSON or human text'),
        ('mark','Record a bounded unverified observation'),('scene','Record a verified current scene-journal summary'),
        ('cancel','Request cancellation of a running session'),
        ('run','Run one fixed native headless project sample locally')):
        command=monitor_sub.add_parser(verb,allow_abbrev=False,help=description)
        command.add_argument('--journal',required=True,help='Project-relative private single-directory name')
        command.add_argument('--session',required=verb!='status',help='Safe local session identifier')
        if verb=='create':
            command.add_argument('--agent',required=True,help='Safe local agent identifier')
        elif verb=='status':
            command.add_argument('--format',choices=('json','text'),default='json')
        elif verb=='mark':
            command.add_argument('--observation',required=True,help='Workspace-relative redacted observation JSON')
        elif verb=='scene':
            command.add_argument('--scene',required=True,help='Workspace-relative scene to audit without modifying it')
        elif verb=='run':
            command.add_argument('--project',required=True,help='Trusted project file under the workspace')
            command.add_argument('--frames',required=True,type=int,help='Native headless frames, 1 through 3600')
    gameplay=cmds.add_parser('gameplay',help='Evaluate gameplay design and observed runtime invariants')
    validate_gameplay=gameplay.add_subparsers(dest='sub',required=True).add_parser(
        'validate',allow_abbrev=False,help='Join native telemetry, game-specific checks and optional level/mission checks')
    validate_gameplay.add_argument('--suite',required=True,help='Workspace-relative gameplay-validation v1 JSON')
    validate_gameplay.add_argument('--require-pass',action='store_true',help='Return exit 3 if any evaluated check fails')
    direction=cmds.add_parser('art-direction',help='Review a scoped 2D art direction against pinned art')
    render=direction.add_subparsers(dest='sub',required=True).add_parser(
        'render',allow_abbrev=False,help='Render a preset to a new folder and measure its native-resolution difference')
    render.add_argument('--profile',required=True,help='Workspace-relative art-direction v1 JSON')
    render.add_argument('--preset',required=True,help='Declared preset identifier')
    render.add_argument('--out',required=True,help='New output directory in an existing local parent')
    render.add_argument('--require-match',action='store_true',help='Publish nothing and exit 3 if the reference gate fails')
    design=cmds.add_parser('design',help='Analyze a bounded structured game design model')
    analyze=design.add_subparsers(dest='sub',required=True).add_parser(
        'analyze',allow_abbrev=False,help='Simulate progression constraints, economy and combat without changing files')
    analyze.add_argument('--spec',required=True,help='Workspace-relative game-design v1 JSON')
    analyze.add_argument('--seed',required=True,type=int,help='Deterministic analysis seed 0..4294967295')
    analyze.add_argument('--trials',required=True,type=int,help='Trials per difficulty from 1 through 4096')
    analyze.add_argument('--require-pass',action='store_true',help='Return exit 3 if an observed restriction fails')
    metrics=cmds.add_parser('metrics',help='Report measured production and runtime metrics')
    metrics_report=metrics.add_subparsers(dest='sub',required=True).add_parser(
        'report',allow_abbrev=False,help='Aggregate explicit observed events without changing the workspace')
    metrics_report.add_argument('--events',required=True,help='Workspace-relative metrics events JSON')
    context=cmds.add_parser('context',help='Build bounded, selective context for agents')
    xs=context.add_subparsers(dest='sub',required=True)
    xs.add_parser('import-surfaces',allow_abbrev=False,help='List audited import boundaries without loading project content')
    gather=xs.add_parser('gather',help='Batch tools, document excerpts, diagnostics and inert import audit')
    gather.add_argument('--plan',required=True);gather.add_argument('--max-bytes',type=int,default=8192)
    for kind in ('query','summary','delta'):
        op=xs.add_parser(kind);op.add_argument('path')
        op.add_argument('--expected-revision',required=kind!='query')
        op.add_argument('--contains',default='');op.add_argument('--limit',type=int)
        op.add_argument('--cursor')
        if kind in ('query','summary'):
            op.add_argument('--parent')
        if kind=='query':
            op.add_argument('--roots',action='store_true')
            op.add_argument('--has',choices=['sprite','motion','collider2d'])
            op.add_argument('--fields')
            op.add_argument('--max-bytes',type=int,default=8192)
        if kind=='summary':
            op.add_argument('--depth',type=int,default=2)
        if kind=='delta':
            op.add_argument('--base-revision',required=True)
            op.add_argument('--kind',choices=['added','removed','changed']);op.add_argument('--fields')
    ix=xs.add_parser('index',help='Query the local project index; --cache explicitly opts into storing projections')
    ix.add_argument('--source',action='append',required=True);ix.add_argument('--cache',action='store_true')
    for option in ('kind','contains','property','role','target','incoming','expected-revision'):
        ix.add_argument('--'+option)
    ix.add_argument('--limit',type=int);ix.add_argument('--offset',type=int);ix.add_argument('--diagnostics',action='store_true')
    semantic=xs.add_parser('semantic',help='Query source, documentation and scene symbols in one revision')
    semantic.add_argument('--source',action='append',required=True)
    semantic.add_argument('--asset',action='append',help='Explicit asset scope; indexed metadata, not contents')
    for flag in ('kind','purpose','role','target','incoming','expected-revision'):
        semantic.add_argument('--'+flag)
    semantic.add_argument('--contains',default='')
    semantic.add_argument('--property',dest='property_name')
    semantic.add_argument('--usage',choices=['unused-within-scope'])
    semantic.add_argument('--diagnostics',action='store_true')
    semantic.add_argument('--limit',type=int,default=30)
    semantic.add_argument('--offset',type=int,default=0)
    semantic.add_argument('--max-bytes',type=int,default=16000)
    semantic.add_argument('--wait-ms',type=int)
    semantic.add_argument('--fingerprints',action='store_true')
    semantic.add_argument('--baseline',help='Compare with a previous semantic fingerprint JSON in the workspace')
    for n in ('inspect','validate'):
        c=cmds.add_parser(n);c.add_argument('path')
    c=cmds.add_parser('query');c.add_argument('path')
    c.add_argument('--contains',default='');c.add_argument('--parent');c.add_argument('--roots',action='store_true')
    c.add_argument('--has',choices=['sprite','motion','collider2d']);c.add_argument('--fields',help='Comma-separated field names')
    c.add_argument('--limit',type=int,default=30);c.add_argument('--offset',type=int,default=0)
    c.add_argument('--expected-revision')
    c=cmds.add_parser('npc');ns=c.add_subparsers(dest='sub',required=True)
    for name in ('plan','apply-action'):
        sub=ns.add_parser(name);sub.add_argument('request',help='Workspace-relative GOAP request JSON')
    simulate=ns.add_parser('simulate',allow_abbrev=False,help='Run a bounded authored fictional gameplay scenario')
    simulate.add_argument('--scenario',required=True,help='Workspace-relative NPC simulation JSON')
    simulate.add_argument('--require-goal',action='store_true',help='Return exit 3 if a declared goal is never reached')
    c=cmds.add_parser('project',help='Initialize, migrate, seal or verify a game directory (CLI only)')
    ps=c.add_subparsers(dest='sub',required=True)
    migrate=ps.add_parser('migrate')
    migrate.add_argument('--id',required=True,dest='kit_project_id')
    migrate.add_argument('--entry',default='project.json')
    init=ps.add_parser('init',help='Initialize an empty directory from a verified local seed')
    init.add_argument('--id',required=True,dest='kit_project_id')
    init.add_argument('--source',required=True)
    ps.add_parser('seal')
    ps.add_parser('check').add_argument('--strict',action='store_true',
                                        help='Also require the normative layout documents')
    c=cmds.add_parser('level',help='Check a top-down game map against design constraints')
    ls=c.add_subparsers(dest='sub',required=True)
    check=ls.add_parser('check')
    check.add_argument('--project',required=True);check.add_argument('--rules')
    blockout=ls.add_parser('blockout',allow_abbrev=False,help='Assemble, inspect and replay a modular 2D greybox')
    blockout.add_argument('--spec',required=True,help='Workspace-relative level-blockout v1 specification')
    blockout.add_argument('--require-pass',action='store_true',help='Return exit 3 if a goal or sight gate fails')
    c=cmds.add_parser('visual-script',help='Inspect, run or diff a typed gameplay graph')
    vs=c.add_subparsers(dest='sub',required=True)
    for name in ('inspect','run','diff'):
        graph=vs.add_parser(name);graph.add_argument('graph')
        if name=='diff': graph.add_argument('after')
        if name=='run':
            graph.add_argument('inputs');graph.add_argument('--state')
            graph.add_argument('--max-steps',type=int,default=1024)
            graph.add_argument('--trace',type=int,default=0)
    compile_profile=vs.add_parser('profile',allow_abbrev=False,help='Evaluate a typed visual profile')
    compile_profile.add_argument('--plan',required=True)
    profile_diff=vs.add_parser('profile-diff',allow_abbrev=False,help='Compare validated profile structures')
    profile_diff.add_argument('--before',required=True);profile_diff.add_argument('--after',required=True)
    profile_edit=vs.add_parser('profile-edit',allow_abbrev=False,help='Return a typed constant edit after exact-revision review')
    for arg in ('plan','node','value','expected-sha'):
        profile_edit.add_argument('--'+arg,required=True)
    replay=cmds.add_parser('replay',help='Record, reproduce and inspect deterministic local gameplay')
    rp=replay.add_subparsers(dest='sub',required=True)
    record=rp.add_parser('capture');record.add_argument('--input');record.add_argument('--frames',required=True,type=int);record.add_argument('--out',required=True)
    run=rp.add_parser('reproduce');run.add_argument('--capsule',required=True);run.add_argument('--current-input')
    run.add_argument('--allow-engine-change',action='store_true')
    compare=rp.add_parser('compare');compare.add_argument('--baseline',required=True);compare.add_argument('--current',required=True)
    compare.add_argument('--max-ticks',type=int,default=20);compare.add_argument('--tolerance',action='append',default=[])
    cursor=rp.add_parser('travel');cursor.add_argument('--capsule',required=True);cursor.add_argument('--plan',required=True)
    crash=rp.add_parser('crash');crash.add_argument('--input');crash.add_argument('--frames',required=True,type=int)
    crash.add_argument('--timeout-ms',type=int);crash.add_argument('--out',required=True)
    retry=rp.add_parser('reproduce-crash');retry.add_argument('--receipt',required=True);retry.add_argument('--out',required=True)
    share=rp.add_parser('share',help='Export a controls-only, privacy-minimized replay')
    source=share.add_mutually_exclusive_group(required=True)
    source.add_argument('--input');source.add_argument('--capsule')
    share.add_argument('--frames',type=int);share.add_argument('--out',required=True)
    for sub in ('verify-share','unpack-share','reproduce-share'):
        step=rp.add_parser(sub)
        step.add_argument('--share',required=True);step.add_argument('--expect-sha256')
        if sub=='unpack-share':step.add_argument('--out',required=True)
        if sub=='reproduce-share':step.add_argument('--project',required=True)
    prefab=cmds.add_parser('prefab',help='Pin, validate or materialize linked local prefabs')
    pf=prefab.add_subparsers(dest='sub',required=True)
    pin=pf.add_parser('pin');pin.add_argument('path')
    for name in ('validate','materialize','repin'):
        op=pf.add_parser(name);op.add_argument('manifest')
        if name=='repin':
            op.add_argument('--path',required=True)
            op.add_argument('--expect-old',required=True)
    c=cmds.add_parser('scene');sc=c.add_subparsers(dest='sub',required=True)
    for name in ('apply','revert','history','ecs-plan','physics-preview','diff','audit','watch'):
        op=sc.add_parser(name);op.add_argument('path')
        if name=='history':
            op.add_argument('--limit',type=int,default=20);op.add_argument('--offset',type=int,default=0)
        elif name=='watch':
            op.add_argument('--after-revision',required=True);op.add_argument('--timeout-ms',type=int,default=1500)
        else:
            op.add_argument('--expected-revision',required=True)
            if name=='ecs-plan':
                op.add_argument('--snapshot',required=True,help='Workspace-relative authoring ECS snapshot')
            elif name=='diff':
                op.add_argument('--base-revision',required=True);op.add_argument('--kind',choices=['added','removed','changed'])
                op.add_argument('--contains',default='');op.add_argument('--fields');op.add_argument('--limit',type=int,default=30);op.add_argument('--offset',type=int,default=0)
            elif name=='audit':
                op.add_argument('--limit',type=int,default=20);op.add_argument('--offset',type=int,default=0)
            elif name=='physics-preview':
                op.add_argument('--probe',required=True,help='Workspace-relative probe JSON')
            else:
                op.add_argument('--actor',default='local-agent')
        if name=='apply':
            op.add_argument('--ops',required=True,help='Workspace-relative command JSON file')
            op.add_argument('--dry-run',action='store_true')
        if name=='revert': op.add_argument('transaction')
    for protocol,help in (('rpc','JSON-RPC 2.0 over stdin/stdout'),
                          ('mcp','MCP tools-only (2025-11-25) over stdin/stdout')):
        c=cmds.add_parser(protocol,help=help)
        c.add_argument('--allow-write',action='store_true')
    return p.parse_args(argv)


def option_args(options):
    out=[]
    for k,v in options.items():
        key='--'+k.replace('_','-')
        if v is True:
            out.append(key)
        elif v is not False and v is not None:
            for value in v if isinstance(v,list) else [v]:
                out.extend([key,str(value)])
    return out


def main(argv=None):
    try:
        opt=vars(parse(argv));cmd=opt.pop('command')
        root=opt.pop('workspace');explicit_engine=opt.pop('engine')
        acl,project_id,actor=(opt.pop(k) for k in ('access_policy','project_id','session_actor'))
        approval_inbox,approval_key=(opt.pop(k) for k in ('approval_inbox','approval_key'))
        native_pin=opt.pop('engine_sha256')
        budget_dir=opt.pop('isolated_budget')
        if budget_dir is not None and (cmd not in ('rpc','mcp') or not all(
                (acl,project_id,actor,native_pin,explicit_engine))):
            raise Fault('MR_BUDGET_CONFIG',
                        'Isolated budget requires managed RPC/MCP with an explicit engine, pin and host identity.')
        engine=explicit_engine if explicit_engine is not None else os.environ.get(
            'MOSSRAIL_ENGINE',str(ROOT/'build/engine'))
        if native_pin is not None:
            from mossrail_bounded_engine import PIN
            if not PIN.fullmatch(native_pin):
                raise Fault('MR_BOUND_PIN','Supply the trusted lowercase native SHA-256.')
        managed=None
        if any(v is not None for v in (acl,project_id,actor,approval_inbox,approval_key,native_pin)):
            if cmd not in ('rpc','mcp') or not all(v is not None for v in (acl,project_id,actor)):
                raise Fault('MR_POLICY_SUBJECT','Managed stdio requires --access-policy, --project-id and --session-actor.')
            from mossrail_managed_session import ManagedSession
            managed=ManagedSession.open(acl,root,project_id,actor,approval_inbox,approval_key)
        native_budget=None
        if budget_dir is not None:
            from mossrail_managed_budget import ManagedBudget
            from mossrail_native_slots import NativeSlots
            native_budget=ManagedBudget(NativeSlots.open(budget_dir,root,project_id))

        if cmd=='kernel':
            from mossrail_kernel import run as kernel_run
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(kernel_run(w,**opt)))
            return 0
        if cmd=='foundation':
            from mossrail_foundation import run as foundation_run
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(foundation_run(w,**opt)))
            return 0
        if cmd=='architecture':
            from mossrail_architecture import run as architecture_run
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(architecture_run(w,**opt)))
            return 0
        if cmd=='pixelorama':
            from mossrail_pixelorama_import import run as pixelorama_import
            with Workspace(root,engine,read_only=True) as w:
                spec=decode(w.read(opt['plan'],64*1024)[0])
                sys.stdout.buffer.write(encode(pixelorama_import(w,spec)))
            return 0
        if cmd=='governance':
            from mossrail_governance import run as governance_run
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(governance_run(w,**opt)))
            return 0
        if cmd=='optimize':
            from mossrail_optimize import run as optimize_run
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(optimize_run(w,**opt)))
            return 0
        if cmd=='specialized':
            from mossrail_specialized import catalog, run
            if opt.pop('sub') == 'catalog':
                sys.stdout.buffer.write(encode(catalog()))
            else:
                with Workspace(root,engine,read_only=True) as w:
                    sys.stdout.buffer.write(run(w,**opt))
            return 0
        if cmd=='agent-benchmark':
            from mossrail_agent_benchmark import catalogue,baseline,plan,compare
            mode=opt.pop('sub')
            fn={'cases':catalogue,'baseline':baseline,'plan':plan,'compare':compare}[mode]
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(fn(w,**opt)))
            return 0
        if cmd=='platforms':
            from mossrail_platforms import catalog,probe_host,desktop,web_bundle,apple_bundle,xr_read
            mode=opt.pop('sub')
            if mode=='inspect-android':
                from mossrail_platform_android import inspect
                result=inspect(**opt)
            elif mode=='catalog':
                result=catalog()
            else:
                with Workspace(root,engine,read_only=mode in ('probe','xr') or mode=='desktop' and not opt.get('out')) as w:
                    if mode=='probe':
                        from mossrail_platform_vulkan import probe
                        result={**probe_host(w),'vulkan':probe()}
                    elif mode=='desktop':
                        result=desktop(w,**opt)
                    elif mode=='web':
                        result=web_bundle(w,opt['base'],opt['out'],not opt['force_canvas'])
                    elif mode=='apple':
                        result=apple_bundle(w,**opt)
                    else:
                        result=xr_read(w,opt['snapshot'])
            sys.stdout.buffer.write(encode(result))
            return 0
        if cmd=='test-framework':
            from mossrail_test_framework import catalog as qa_catalog, run as qa_run
            if opt['sub']=='device':
                from mossrail_test_devices import observe_android,verify_receipt
                device=observe_android(opt['adb'],opt['serial'],adb_sha256=opt['adb_sha256'],
                                       authorized=opt['authorize_usb'])
                proof=verify_receipt(root,opt['receipt'],expected_sha256=opt['receipt_sha256'],
                                     artifact=opt['artifact'],instrumentation_sha256=opt['instrumentation_sha256'],
                                     device=device)
                sys.stdout.buffer.write(encode(proof))
                return 0 if proof['passed'] else 2
            if opt['sub']=='catalog':
                sys.stdout.buffer.write(encode(qa_catalog()))
                return 0
            with Workspace(root,engine,read_only=True) as w:
                report=qa_run(w)
            sys.stdout.buffer.write(encode(report))
            if opt.get('require_device') and not report['physical_device_verified']:
                return 3
            return 0 if report['local_ok'] else 1
        if cmd=='genres':
            from mossrail_genres import run as genre_run
            with Workspace(root,engine,read_only=opt['sub']!='scaffold') as w:
                sys.stdout.buffer.write(encode(genre_run(w,**opt)))
            return 0
        if cmd=='render3d':
            mode=opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                if mode=='visibility':
                    from mossrail_render3d_visibility import run as run_render3d
                    sys.stdout.buffer.write(encode(run_render3d(w,**opt)))
                elif mode=='present':
                    from mossrail_render3d_presentation_job import run as present_render3d
                    sys.stdout.buffer.write(present_render3d(w,**opt))
                elif mode=='displays':
                    from mossrail_render3d_displays_job import run as run_displays
                    sys.stdout.buffer.write(run_displays(w,**opt))
                else:
                    from mossrail_render3d_post_job import run as post_render3d
                    sys.stdout.buffer.write(post_render3d(w,**opt))
            return 0
        if cmd=='render2d':
            from mossrail_render2d import run as run_render2d
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(run_render2d(w,**opt))
            return 0
        if cmd=='components':
            from mossrail_components import run as run_components
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(run_components(w,**opt))
            return 0
        if cmd=='build-system':
            from mossrail_build_system import run as run_build_system
            sys.stdout.buffer.write(run_build_system(root,engine,**opt))
            return 0
        if cmd=='game-ui':
            from mossrail_game_ui import run as run_game_ui
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(run_game_ui(w,opt['scene'],opt['sub']))
            return 0
        if cmd=='world-stream':
            from mossrail_open_world import run as run_open_world
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(run_open_world(w,**opt)))
            return 0
        if cmd=='art-workflow':
            from mossrail_art_workflow import sprites,inspect_ora,inspect_aseprite,mesh
            action=opt.pop('sub')
            fn={'sprites':sprites,'inspect-ora':inspect_ora,'inspect-aseprite':inspect_aseprite,'mesh':mesh}[action]
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(fn(w,**opt))
            return 0
        if cmd=='lighting':
            from mossrail_lighting import run as light_bake
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(light_bake(w,opt['scene'],opt['format'])))
            return 0
        if cmd=='animation3d':
            from mossrail_anim3d_flow import run as run_anim3d,import_samples
            with Workspace(root,engine,read_only=True) as w:
                if opt['sub']=='import-samples':
                    result=import_samples(w,engine,opt['motion'])
                elif opt['sub']=='stream-read':
                    from mossrail_anim3d_stream import unpack
                    data=decode(w.read(opt['file'],16*1024*1024)[0])
                    stream=data.get('stream',data) if isinstance(data,dict) else data
                    result={'frames':unpack(stream,opt['first'],opt['count'])}
                else:
                    result=run_anim3d(w,engine,opt['plan'])
            sys.stdout.buffer.write(encode(result))
            return 0
        if cmd=='ecs-flow':
            from mossrail_ecs_flow import run as run_ecs_flow
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(run_ecs_flow(w,engine,opt['plan'])))
            return 0
        if cmd=='vfx':
            from mossrail_vfx import run as run_vfx, template as vfx_template
            if opt.pop('sub')=='preset':
                sys.stdout.buffer.write(encode(vfx_template(opt['name'])))
                return 0
            with Workspace(root,engine,read_only=True) as w:
                result=run_vfx(w,**opt)
            sys.stdout.buffer.write(encode(result))
            return 0
        if cmd=='arena':
            from mossrail_arena import run as run_arena,feedback_track
            with Workspace(root,engine,read_only=True) as w:
                report=run_arena(w,opt['scenario'])
            sys.stdout.buffer.write(encode(feedback_track(report) if opt['format']=='feedback-track' else report))
            return 0
        if cmd=='profiler':
            from mossrail_profiler import capture as capture_profile
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                data,exit_code=capture_profile(w,root,engine,**opt)
            sys.stdout.buffer.write(data)
            return exit_code
        if cmd=='simulate':
            from mossrail_sim_gameplay import run as simulate_gameplay
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                result=simulate_gameplay(w,root,engine,**opt)
            sys.stdout.buffer.write(encode(result))
            return 0
        if cmd=='material':
            from mossrail_material_pipeline import run as run_material
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                result=run_material(w,**opt)
            sys.stdout.buffer.write(result if isinstance(result,bytes) else encode(result))
            return 0
        if cmd=='controller':
            from mossrail_controller import run as run_controller
            with Workspace(root,engine,read_only=True) as w:
                sys.stdout.buffer.write(encode(run_controller(w,opt['course'])))
            return 0
        if cmd=='asset-build':
            from mossrail_asset_build import BLOCK, build as build_assets
            with Workspace(root,engine,read_only=True) as w:
                report=build_assets(w,root,**opt)
            if isinstance(report,bytes):
                for offset in range(0,len(report),BLOCK):
                    sys.stdout.buffer.write(report[offset:offset+BLOCK])
            else:
                sys.stdout.buffer.write(encode(report))
            return 0
        if cmd=='balance':
            from mossrail_balance_lab import run as balance_run
            from mossrail_balance_reports import export_csv
            with Workspace(root,engine,read_only=True) as w:
                report=balance_run(w,opt['spec'],opt['candidate'],opt['seed'],opt['trials'])
            if opt['format']=='csv':
                sys.stdout.buffer.write(export_csv(report).encode('utf-8'))
            else:
                sys.stdout.buffer.write(encode(report))
            return 3 if opt['require_pass'] and not report['passed'] else 0
        if cmd=='api':
            if opt['sub']=='describe':
                from mossrail_agent_contracts import describe
                sys.stdout.buffer.write(encode(describe(METHODS,capabilities())))
                return 0
            if opt['sub']=='session-fd':
                from mossrail_agent_ipc import serve_fd
                return serve_fd(root,engine,opt['fd'],opt['method'],opt['actor'],opt['allow_write'])
            from mossrail_agent_ipc import serve
            return serve(root,engine,opt['socket'],opt['method'],opt['actor'],opt['allow_write'])
        if cmd=='tool':
            from mossrail_cli_tools import catalog,schema,run
            verb=opt['sub']
            if verb=='list':
                result={**catalog(),'direct':[
                    {'family':'init','entrypoint':'mossrail project init'},
                    {'family':'inspect','entrypoint':'mossrail inspect'},
                    {'family':'query','entrypoint':'mossrail query'},
                    {'family':'scene','entrypoint':'mossrail scene'},
                    {'family':'replay','entrypoint':'mossrail replay'},
                    {'family':'validate','entrypoint':'mossrail validate'},
                    {'family':'diagnose','entrypoint':'mossrail diagnostics'},
                    {'family':'docs','entrypoint':'mossrail docs index'},
                ]}
            elif verb=='schema':
                result=schema(opt['name'])
            else:
                with Workspace(root,engine,read_only=True) as w:
                    request=decode(w.read(opt['request'],RPC_LIMIT)[0])
                    result=run(opt['name'],request,w)
            sys.stdout.buffer.write(encode(result))
            return 0
        if cmd=='completion':
            from mossrail_cli_completion import complete
            from mossrail_cli_tools import catalog
            description=catalog()
            rows=description.get('tools',[]) if isinstance(description,dict) else description
            names=[row['name'] for row in rows]
            sys.stdout.write(complete(opt['shell'],ROOT/'docs/generated/CLI-REFERENCE.json',names))
            return 0
        if cmd=='batch':
            from mossrail_cli_batch import run
            from mossrail_cli_output import render
            with Workspace(root,engine,read_only=not opt['apply']) as w:
                plan=decode(w.read(opt['plan'],RPC_LIMIT)[0])
                result=run(plan,dispatch,w,dry_run=opt['dry_run'],apply=opt['apply'],
                           timeout_ms=opt['timeout_ms'],cancel_file=opt['cancel_file'])
            out=render(result,format=opt['format'],quiet=opt['quiet'],verbose=opt['verbose'])
            sys.stdout.buffer.write(out)
            if result['ok']:return 0
            if result['status']=='cancelled':return 130
            if result['status']=='timed_out':return 124
            diagnostic=result.get('diagnostic') or {}
            return 3 if diagnostic.get('code') in ('MR_CONFLICT','MR_BUSY') else 2

        if cmd=='collab':
            if opt['sub'] in ('merge-plan','merge-verify','merge-promote'):
                from mossrail_collab_git import ReviewError
                from mossrail_collab_merge import preview_merge
                inputs=(root,opt['branch'],opt['base'],opt['local'],opt['incoming'],opt['path'])
                try:
                    if opt['sub']=='merge-plan':
                        result=preview_merge(*inputs)
                    elif opt['sub']=='merge-promote':
                        if opt['approval_receipt'] is not None and any(
                                opt[key] is None for key in ('authority','journal','approve_review')):
                            raise Fault('MR_COLLAB_REF_SIGNATURE','Receipt requires managed authority, journal, and exact review approval.')
                        if opt['authority'] is None and opt['journal'] is None:
                            from mossrail_collab_merge_promote import promote
                            result=promote(*inputs,opt['plan'],opt['candidate'],opt['resolve'],
                                           operator=opt['operator'],approve_review=opt['approve_review'])
                        else:
                            if opt['authority'] is None or opt['journal'] is None:
                                raise Fault('MR_COLLAB_REF_AUTHORITY_SCOPE','Provide both --authority and --journal.')
                            from mossrail_collab_ref_transaction import managed_promote
                            result=managed_promote(*inputs,opt['plan'],opt['candidate'],opt['resolve'],
                                operator=opt['operator'],approve_review=opt['approve_review'],
                                authority_file=opt['authority'],journal_path=opt['journal'],
                                receipt_path=opt['approval_receipt'])
                    elif opt['whole_tree']:
                        from mossrail_collab_merge_full import verify_full
                        result=verify_full(*inputs,opt['plan'],opt['candidate'],opt['resolve'])
                    else:
                        from mossrail_collab_merge_resolution import verify_candidate
                        result=verify_candidate(*inputs,opt['plan'],opt['candidate'],opt['resolve'])
                except ReviewError as exc:
                    raise Fault(exc.code,str(exc)) from exc
                sys.stdout.buffer.write(encode(result))
                return 0
            if opt['sub']=='merge-rollback':
                from mossrail_collab_git import ReviewError
                from mossrail_collab_ref_rollback import rollback
                try:
                    result=rollback(root,opt['branch'],opt['authority'],opt['journal'],
                                    opt['transaction'],opt['corrective'],
                                    approve_review=opt['approve_review'],
                                    receipt_path=opt['approval_receipt'])
                except ReviewError as exc:
                    raise Fault(exc.code,str(exc)) from exc
                sys.stdout.buffer.write(encode(result))
                return 0
            if opt['sub']=='merge-reconcile':
                from mossrail_collab_git import ReviewError
                from mossrail_collab_ref_transaction import reconcile
                try:
                    result=reconcile(root,opt['branch'],opt['authority'],opt['journal'],
                                     opt['transaction'],record=opt['record'])
                except ReviewError as exc:
                    raise Fault(exc.code,str(exc)) from exc
                sys.stdout.buffer.write(encode(result))
                return 0
            if opt['sub']=='approval':
                from mossrail_approval_operator import operate
                from mossrail_collab_handoff import read_request_payload
                params=decode(read_request_payload(opt['request']))
                result=operate(root,opt['policy'],opt['approval_project'],opt['actor'],engine,opt['pin'],
                               opt['inbox'],opt['key'],opt['method'],params,
                               approve_review=opt['approve_review'],ttl=opt['ttl'])
                sys.stdout.buffer.write(encode(result))
                return 0
            if opt['sub'] in ('branch-create','branch-advance'):
                from mossrail_access_policy import identifier
                from mossrail_collab_git import ReviewError
                from mossrail_collab_refs import create, fast_forward
                from mossrail_collab_ancestry import verify_fast_forward
                if not identifier(opt['operator']):
                    raise Fault('MR_ARGUMENT','Supply one bounded operator label.')
                try:
                    if opt['sub']=='branch-create':
                        receipt=create(root,opt['branch'],opt['target'],commit=opt['commit'])
                    else:
                        receipt=fast_forward(root,opt['branch'],opt['expected'],opt['target'],
                                             verify_fast_forward=verify_fast_forward,commit=opt['commit'])
                except ReviewError as exc:
                    raise Fault(exc.code,str(exc)) from exc
                sys.stdout.buffer.write(encode({**receipt,'operator_label':opt['operator'],
                                                'operator_authenticated':False}))
                return 0
            if opt['sub']=='native-check':
                from mossrail_bounded_engine import RunnerError, run_engine
                with Workspace(root,engine,read_only=True) as w:
                    scene=w.read(opt['scene'],512*1024)[0] if opt['scene'] else None
                try:
                    sys.stdout.buffer.write(encode(run_engine(Path(engine),opt['sha256'],opt['operation'],scene=scene)))
                except RunnerError as exc:
                    raise Fault(exc.code,str(exc)) from exc
                return 0
            from mossrail_collab_git import ReviewError, review
            try:
                sys.stdout.buffer.write(encode(review(root,opt['commit'],opt['path'],branch=opt['branch'])))
            except ReviewError as exc:
                raise Fault(exc.code,str(exc)) from exc
            return 0
        if cmd=='docs':
            import mossrail_docs_index
            return mossrail_docs_index.main(['--check'] if opt['check'] else [])
        if cmd=='context':
            verb=opt.pop('sub')
            if verb=='import-surfaces':
                from mossrail_import_surfaces import catalog
                sys.stdout.buffer.write(encode(catalog()))
                return 0
            if verb=='semantic':
                from mossrail_semantic import run
                sys.stdout.buffer.write(encode(run(root,**opt)))
                return 0
            if verb=='index':
                import mossrail_project_index
                return mossrail_project_index.main([root,*option_args(opt)])
            if verb in ('summary','delta'):
                import mossrail_context_delta
                path=opt.pop('path')
                return mossrail_context_delta.main(['--workspace',root,'--engine',engine,verb,path,*option_args(opt)])
            with Workspace(root,engine,read_only=True) as w:
                if verb=='query':
                    from mossrail_compact_query import query
                    if opt.get('fields') is not None:
                        opt['fields']=opt['fields'].split(',')
                    if opt.get('limit') is None:
                        del opt['limit']
                    out=query(w,**opt)
                else:
                    from mossrail_context_gather import gather
                    out=gather(w,opt['plan'],opt['max_bytes'],METHODS)
            sys.stdout.buffer.write(encode(out))
            return 0
        if cmd=='npc' and opt['sub']=='simulate':
            from mossrail_npc_sim import run
            with Workspace(root,engine,read_only=True) as w:
                out=run(w,opt['scenario'])
            sys.stdout.buffer.write(encode(out))
            return 3 if opt['require_goal'] and not out['passed'] else 0
        if cmd=='cinematic':
            from mossrail_cinematic import render as render_sequence
            opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                out=render_sequence(w,opt)
            sys.stdout.buffer.write(encode(out))
            return 0
        if cmd=='feedback':
            from mossrail_feedback import capture,spatial
            phase=opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                out=(capture if phase=='capture' else spatial)(w,opt)
            sys.stdout.buffer.write(encode(out))
            return 0
        if cmd=='diagnostics':
            from mossrail_diagnostics import report
            with Workspace(root,engine,read_only=True) as w:
                out=report(w,opt['manifest'])
            sys.stdout.buffer.write(encode(out))
            return 3 if opt['require_clean'] and not out['clean'] else 0
        if cmd=='cycle':
            from mossrail_cycle import run as run_cycle
            with Workspace(root,engine,read_only=True) as w:
                out=run_cycle(w,opt['recipe'],target=opt.get('out'),approval=opt.get('approve_sha'))
            sys.stdout.buffer.write(encode(out))
            return 0
        if cmd=='procedural':
            from mossrail_procedural import preview
            with Workspace(root,engine,read_only=True) as w:
                out=preview(w,opt['plan'],opt['region'],opt['variant'])
            sys.stdout.buffer.write(encode(out))
            return 3 if opt['require_pass'] and not out['passed'] else 0
        if cmd=='monitor':
            from mossrail_monitor import dispatch as monitor_dispatch
            sub=opt.pop('sub')
            with Workspace(root,engine,read_only=(sub=='status')) as w:
                out,status=monitor_dispatch(w,sub,opt)
            sys.stdout.buffer.write(out.encode('utf-8') if isinstance(out,str) else encode(out))
            return status
        if cmd=='gameplay':
            from mossrail_gameplay_validation import report
            with Workspace(root,engine,read_only=True) as w:
                out=report(w,opt['suite'])
            sys.stdout.buffer.write(encode(out))
            return 3 if opt['require_pass'] and not out['passed'] else 0
        if cmd=='art-direction':
            from mossrail_art_direction import render
            with Workspace(root,engine,read_only=True) as w:
                out,status=render(w,opt['profile'],opt['preset'],opt['out'],opt['require_match'])
            sys.stdout.buffer.write(encode(out))
            return status
        if cmd=='design':
            from mossrail_game_design import analyze
            with Workspace(root,engine,read_only=True) as w:
                out=analyze(w,opt['spec'],opt['seed'],opt['trials'])
            sys.stdout.buffer.write(encode(out))
            return 3 if opt['require_pass'] and not out['passed'] else 0
        if cmd=='metrics':
            from mossrail_metrics import report
            with Workspace(root,engine,read_only=True) as w:
                out=report(w,opt['events'])
            sys.stdout.buffer.write(encode(out))
            return 0
        if cmd=='capabilities':
            print(encode(capabilities()).decode().rstrip('\n'));return 0
        if cmd=='replay':
            verb=opt.pop('sub')
            local=['--project',str(root),'--engine',str(engine)]
            def replay_flags(options):
                out=[]
                for k,v in options.items():
                    if v is True:
                        out.append('--'+k.replace('_','-'))
                    elif v is not False and v is not None:
                        for value in v if isinstance(v,list) else [v]:
                            out.extend(['--'+k.replace('_','-'),str(value)])
                return out
            if verb in ('capture','reproduce'):
                import replay_capsule
                return replay_capsule.main(['export' if verb=='capture' else verb,*local,*replay_flags(opt)])
            if verb=='compare':
                import replay_compare
                return replay_compare.main(replay_flags(opt))
            if verb=='travel':
                import mossrail_replay_time_travel
                return mossrail_replay_time_travel.main([*local,*replay_flags(opt)])
            if verb in ('crash','reproduce-crash'):
                import replay_crash
                return replay_crash.main(['run' if verb=='crash' else 'reproduce',*local,*replay_flags(opt)])
            if verb in ('share','verify-share','unpack-share','reproduce-share'):
                import mossrail_replay_share
                action='export' if verb=='share' else verb.removesuffix('-share')
                if verb=='reproduce-share':
                    opt['engine']=engine
                return mossrail_replay_share.main(['--root',str(root),action,*replay_flags(opt)])
            raise Fault('MR_ARGUMENT','Unknown replay command.')
        if cmd=='prefab':
            from mossrail_linked_prefabs import main as linked_prefabs
            verb=opt['sub']
            args=[verb,opt['path'] if verb=='pin' else opt['manifest']]
            if verb=='repin':args.extend(['--path',opt['path'],'--expect-old',opt['expect_old']])
            return linked_prefabs(['--workspace',str(root),'--engine',str(engine),*args])
        if cmd=='project':
            from mossrail_project_kit import ProjectError, run
            if 'kit_project_id' in opt:
                opt['project_id']=opt.pop('kit_project_id')
            try:
                report=run(root,opt.pop('sub'),**opt)
            except ProjectError as exc:
                raise Fault(exc.code,str(exc)) from exc
            sys.stdout.buffer.write(encode(report))
            return 0 if report['ok'] else 3
        if cmd=='visual-script' and opt['sub'] in ('profile','profile-diff','profile-edit'):
            from mossrail_visual_profile import compute,diff,edit
            action=opt.pop('sub')
            with Workspace(root,engine,read_only=True) as w:
                out=(compute if action=='profile' else diff if action=='profile-diff' else edit)(w,**opt)
            sys.stdout.buffer.write(encode(out))
            return 0
        if cmd=='visual-script':
            from mossrail_visual_script import Graph, GraphError, graph_diff
            op=opt.pop('sub')
            try:
                with Workspace(root,engine,read_only=True) as w:
                    def load(path): return decode(w.read(path,256*1024)[0])
                    before=load(opt['graph'])
                    if op=='diff': result=graph_diff(before,load(opt['after']))
                    elif op=='inspect': result=Graph(before).inspect()
                    else:
                        state=load(opt['state']) if opt['state'] else None
                        if opt['state'] and type(state) is not dict:
                            raise GraphError('GRAPH_SCHEMA','/state','Expected state object.')
                        result=Graph(before).run(load(opt['inputs']),state=state,
                                                 max_steps=opt['max_steps'],trace_limit=opt['trace'])
                sys.stdout.buffer.write(encode({'ok':True,'result':result}));return 0
            except GraphError as exc:
                raise Fault(exc.diagnostic['code'],exc.diagnostic['message'],
                            location=exc.diagnostic['location']) from exc
        if cmd=='level':
            if opt.pop('sub')=='blockout':
                from mossrail_level_blockout import report as blockout
                with Workspace(root,engine,read_only=True) as w:
                    result=blockout(w,opt['spec'])
                sys.stdout.buffer.write(encode(result))
                return 3 if opt['require_pass'] and not result['passed'] else 0
            from mossrail_level_check import run as level_check
            with Workspace(root,engine,read_only=True) as w:
                report=level_check(w,**opt)
            sys.stdout.buffer.write(encode(report))
            return 0 if report['ok'] else 1
        with Workspace(root,engine,read_only=cmd in ('rpc','mcp') and not opt.get('allow_write'),
                       native_pin=native_pin,native_budget=native_budget) as w:
            w.managed_session=managed
            if cmd in ('rpc','mcp'):
                adapter=None
                if cmd=='mcp':
                    from mossrail_mcp import Adapter
                    visible=METHODS if managed is None else {k:v for k,v in METHODS.items() if k in managed.methods()}
                    adapter=Adapter(w,visible,dispatch,encode,fault,error,decode(OPERATIONS_SCHEMA.read_bytes()))
                return loop(w,sys.stdin.buffer,sys.stdout.buffer,adapter)
            if cmd=='npc':
                cmd='npc.'+opt.pop('sub').replace('-','_')
                opt['request']=decode(w.read(opt['request'],256*1024)[0])
            if cmd=='scene':
                cmd=opt.pop('sub').replace('-','_')
                if cmd=='apply':opt['operations']=decode(w.read(opt.pop('ops'),RPC_LIMIT)[0])
                if cmd=='physics_preview':opt['probe']=decode(w.read(opt['probe'],RPC_LIMIT)[0])
            if cmd in ('query','diff') and opt['fields'] is not None:
                opt['fields']=opt['fields'].split(',')
            r=dispatch(w,cmd if cmd.startswith('npc.') else 'scene.'+cmd,opt)
        sys.stdout.buffer.write(encode(r))
        return 0
    except KeyboardInterrupt:
        sys.stderr.buffer.write(encode({'ok':False,'diagnostics':[{
            'code':'MR_CLI_INTERRUPTED','severity':'error',
            'message':'Command interrupted; inspect history before retrying any requested write.'}]}))
        return 130
    except Exception as e:
        d=fault(e)
        sys.stderr.buffer.write(encode({'ok':False,'diagnostics':[d]}))
        if d['code'] in ('MR_CONFLICT','MR_BUSY','MR_REVERT_CONFLICT','MR_RECOVERY_CONFLICT'):return 3
        if d['code'] in ('MR_IO','MR_PROJECT_IO','MR_ENGINE_MISSING','MR_ENGINE_TIMEOUT','MR_LEVEL_ENGINE','MR_INTERNAL'):return 4
        return 2


if __name__=='__main__':
    raise SystemExit(main())
