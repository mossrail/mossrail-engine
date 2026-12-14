"""Run shipped architectural contract checks; never execute a program from a plan."""
from hashlib import sha256
import importlib
from pathlib import Path
import shlex
import subprocess
import sys

from mossrail_document import decode,encode,fail

PLAN='mossrail.architecture-plan/v1'
BASE=Path(__file__).resolve().parents[1]
LANES=('visual','contracts','inspection','transactions','runtime','build','release')
RULES={
    1:('equivalente programático para autoria visual','visual'),
    2:('artefatos gerados inspecionáveis','inspection'),
    3:('diagnósticos estruturados','runtime'),
    4:('validação de alterações','transactions'),
    5:('proteção e reversão','transactions'),
    6:('contratos verificáveis e documentados','contracts'),
    7:('extensões e módulos descobríveis','contracts'),
    8:('infraestrutura de testes e critérios reproduzíveis','release'),
    9:('consulta seletiva e paginada','inspection'),
    10:('dependências externas opcionais','runtime'),
    11:('medição de desempenho','runtime'),
    12:('caminho de build/distribuição para projetos do editor','build'),
    13:('automação sem interface gráfica obrigatória','build'),
    14:('rastreabilidade por revisão e autor','transactions'),
    15:('interfaces de produção separadas de demos e sondas','release'),
}

def need(ok,msg,code='MR_ARCHITECTURE_PLAN',**detail):
    if not ok:fail(code,msg,**detail)

def release(root,spec):
    """Verify registered usage routes and checks from real test entry points."""
    from mossrail_agent import capabilities
    from mossrail_agent_reference import help_tree
    need(spec=={'surface':'production-local'},'Expected fixed release audit selector.')
    caps=capabilities()
    surfaced=caps['modules']
    command_paths={tuple(e['path']) for e in help_tree()}
    examples=[]
    for name,v in sorted(surfaced.items()):
        need(type(v) is dict and type(v.get('entrypoint')) is str and type(v.get('docs')) is str,
             'Advertised capability has no usage path or guide.','MR_ARCHITECTURE_SURFACE',module=name)
        doc,_=root.read(v['docs'],4*1024**2)
        need(bool(doc.strip()),'Advertised guide is empty.','MR_ARCHITECTURE_SURFACE',module=name)
        argv=shlex.split(v['entrypoint'])
        need(bool(argv),'Advertised usage is blank.','MR_ARCHITECTURE_SURFACE',module=name)
        producer=None
        if argv[0]=='./mossrail':
            # Check first command including the optional --workspace prefix in shipped usages.
            args=argv[3:] if argv[1:2]==['--workspace'] else argv[1:]
            need(bool(args) and (args[0],) in command_paths,'Advertised CLI family is not installed.',
                 'MR_ARCHITECTURE_SURFACE',module=name)
            if len(args)>1 and not args[1].startswith('-'):
                children=[k for k in command_paths if len(k)==2 and k[0]==args[0]]
                if children:
                    need(tuple(args[:2]) in command_paths,'Advertised CLI subcommand is not installed.',
                         'MR_ARCHITECTURE_SURFACE',module=name)
            producer='mossrail'
        elif argv[0] in ('python3','node'):
            need(len(argv)>1,'Advertised script is missing.','MR_ARCHITECTURE_SURFACE',module=name)
            producer=argv[1]
        elif argv[0]=='make':
            need(len(argv)>1 and argv[1]+':' in root.read('Makefile',512*1024)[0].decode('utf-8'),
                 'Advertised make gate is missing.','MR_ARCHITECTURE_SURFACE',module=name)
            producer='Makefile'
        elif argv[0] in ('build/engine','./build/engine'):
            producer='cli/main.cpp'
        else:
            producer=argv[0].removeprefix('./')
        blob,_=root.read(producer,4*1024**2)
        examples.append({'id':name,'usage':v['entrypoint'],'guide':v['docs'],'guide_sha256':sha256(doc).hexdigest(),
                         'producer':producer,'producer_sha256':sha256(blob).hexdigest()})
    checks=[]
    for script in ('tests/requirements_ledger.py','tests/test_engine_layout.py'):
        file=BASE/script
        need(file.is_file(),'A fixed source acceptance gate is missing.','MR_ARCHITECTURE_TEST')
        try:
            p=subprocess.run([sys.executable,str(file)],cwd=BASE,capture_output=True,timeout=30,
                             env={'PATH':'/usr/local/bin:/usr/bin:/bin','LC_ALL':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1'})
        except (OSError,subprocess.SubprocessError):
            fail('MR_ARCHITECTURE_TEST','A fixed source acceptance gate could not run.')
        need(p.returncode==0 and len(p.stdout)<=16384 and len(p.stderr)<=16384,
             'A fixed source acceptance gate failed.','MR_ARCHITECTURE_TEST',gate=script)
        checks.append({'gate':script,'exit':p.returncode,'stdout_sha256':sha256(p.stdout).hexdigest(),
                       'source_sha256':sha256(file.read_bytes()).hexdigest()})
    return {'schema':'mossrail.architecture-release/v1','verified_usage_routes':len(examples),'gates':checks,
            'interfaces':examples,'scope':'registered public interfaces only; experiments and demos do not become shipped features by listing them'}

def run(root,plan,part=None):
    raw,_=root.read(plan,512*1024)
    d=decode(raw)
    need(type(d) is dict and d.keys()=={'schema','checks'} and d['schema']==PLAN
         and type(d['checks']) is dict and 1<=len(d['checks'])<=len(LANES) and set(d['checks'])<=set(LANES),
         'Expected a typed architecture verification plan.')
    checks=d['checks']
    need(part is None or type(part) is str and part in checks,'Selected check is absent.')
    results={}
    for name in LANES:
        if name not in checks or part is not None and name!=part:
            continue
        spec=checks[name]
        need(type(spec) is dict,'A verification lane requires structured inputs.')
        found=release(root,spec) if name=='release' else importlib.import_module('mossrail_architecture_'+name).run(root.path if name=='build' else root,spec)
        need(type(found) is dict and type(found.get('schema')) is str,'Unexpected verification result.')
        results[name]={'receipt_sha256':sha256(encode(found)).hexdigest(),'result':found}
    ledger=[]
    for k,(title,lane) in RULES.items():
        ledger.append({'id':k,'rule':title,'lane':lane,'receipt_sha256':results[lane]['receipt_sha256'] if lane in results else None})
    return {'schema':'mossrail.architecture-report/v1','plan_sha256':sha256(raw).hexdigest(),
            'scope':'scoped executable contract evidence, not universal certification',
            'checks_run':len(results),'rules':ledger,'checks':results}
