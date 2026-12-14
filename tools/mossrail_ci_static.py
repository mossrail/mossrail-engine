"""Bounded local syntax and changed-file formatting checks. Never execute input."""

from hashlib import sha256
import json
import re
import subprocess
import sys
import warnings

from mossrail_document import Fault, address, fail

VERSION = "mossrail.ci-static/v1"
FILE_LIMIT = 512 * 1024
TOTAL_LIMIT = 8 * 1024 * 1024
PIN = re.compile(r'[a-f0-9]{64}\Z')
SHEBANG = re.compile(r'^#!\s*(?:(?:/usr)?/bin/|/usr/bin/env\s+(?:-S\s+)?)(sh|dash|bash)(?:\s|$)')
SHELL = {'sh':'/bin/dash','dash':'/bin/dash','bash':'/bin/bash'}


def need(ok, message):
    if not ok:
        fail('MR_CI_STATIC_PLAN',message)


def diagnostic(code,message,line=None,column=None):
    d={'severity':'error','code':code,'message':message}
    if type(line) is int and line>0:
        d['line']=line
    if type(column) is int and column>0:
        d['column']=column
    return d


def language(path, text):
    ext=path.rsplit('/',1)[-1].rsplit('.',1)
    ext=ext[-1].lower() if len(ext)==2 else ''
    types={'py':'python','json':'json','yaml':'yaml','yml':'yaml'}
    if ext in types:
        return types[ext]
    first=text.split('\n',1)[0][:256]
    match=SHEBANG.match(first)
    if match:
        return 'bash' if match[1]=='bash' else 'sh'
    if ext in ('bash','sh'):
        return 'unsupported-shell' if first.startswith('#!') else ext
    return 'unsupported'


def formatting(text):
    out=[]
    if text.startswith('\ufeff'):
        out.append(diagnostic('MR_CI_STATIC_FORMAT','UTF-8 BOM is not allowed.',1,1))
    if '\r' in text:
        i=text.index('\r')
        out.append(diagnostic('MR_CI_STATIC_FORMAT','Use LF line endings.',text.count('\n',0,i)+1))
    if text and not text.endswith('\n'):
        out.append(diagnostic('MR_CI_STATIC_FORMAT','Missing final newline.',text.count('\n')+1))
    count=0
    for i,row in enumerate(text.split('\n'),1):
        row=row.removesuffix('\r')
        if row.endswith((' ','\t')):
            count+=1
            if count<=8:
                out.append(diagnostic('MR_CI_STATIC_FORMAT','Trailing horizontal whitespace.',i,len(row.rstrip(' \t'))+1))
    if count>8:
        out.append(diagnostic('MR_CI_STATIC_FORMAT',f'{count-8} additional trailing-whitespace locations omitted.'))
    return out


class StrictJSON(ValueError):
    pass


def json_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise StrictJSON('Duplicate object key.')
        out[key]=value
    return out


def reject_special_float(_):
    raise StrictJSON('Nonstandard non-finite JSON constant.')


def json_floating(value):
    v=float(value)
    if not -sys.float_info.max<=v<=sys.float_info.max:
        raise StrictJSON('JSON number is outside the finite local parser range.')
    return v


def yaml_check(text, backends):
    try:
        import yaml
    except ImportError:
        return ('unavailable',diagnostic('MR_CI_STATIC_UNAVAILABLE','PyYAML is unavailable; YAML syntax was not checked.'))
    backends['yaml']=f'PyYAML {yaml.__version__} parse events (no object construction)'
    try:
        depth=0
        for i,event in enumerate(yaml.parse(text,Loader=yaml.SafeLoader),1):
            if isinstance(event,(yaml.MappingStartEvent,yaml.SequenceStartEvent)):
                depth+=1
            if isinstance(event,(yaml.MappingEndEvent,yaml.SequenceEndEvent)):
                depth-=1
            if i>32768 or depth>64:
                return ('failed',diagnostic('MR_CI_STATIC_LIMIT','YAML event or nesting budget exceeded.'))
    except (yaml.YAMLError, RecursionError) as exc:
        mark=getattr(exc,'problem_mark',None)
        reason=getattr(exc,'problem',None)
        return ('failed',diagnostic('MR_CI_STATIC_SYNTAX',reason[:200] if isinstance(reason,str) else 'YAML parser rejected the input.',
                                    mark.line+1 if mark else None,mark.column+1 if mark else None))
    return (None,None)


def shell_check(kind,text,backends):
    binary=SHELL[kind]
    args=[binary,'--noprofile','--norc','-n','-s'] if kind=='bash' else [binary,'-n','-s']
    try:
        p=subprocess.run(args,input=text.encode('utf-8'),capture_output=True,timeout=4,
                         env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},close_fds=True)
    except OSError:
        return ('unavailable',diagnostic('MR_CI_STATIC_UNAVAILABLE',f'{binary} syntax parser is unavailable.'))
    except subprocess.TimeoutExpired:
        return ('failed',diagnostic('MR_CI_STATIC_LIMIT','Shell parser time limit exceeded.'))
    backends[kind]=binary+' -n (syntax only)'
    if p.returncode:
        text=p.stderr[:1024].decode('utf-8','replace')
        match=re.search(r'(?:\bline\s+|:\s*)(\d+)\s*:',text)
        first=text.split('\n',1)[0].strip()[:220]
        if '\x00' in first:
            first=''
        return ('failed',diagnostic('MR_CI_STATIC_SYNTAX',first or 'Shell parser rejected the input.',
                                    int(match[1]) if match else None))
    return (None,None)


def syntax(kind,text,backends):
    try:
        if kind=='python':
            backends['python']=f'Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} compile-only'
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',SyntaxWarning)
                warnings.simplefilter('ignore',DeprecationWarning)
                compile(text,'<scoped Python input>','exec',dont_inherit=True,optimize=0)
        elif kind=='json':
            backends['json']='Python stdlib JSON strict tokens, finite floats and unique object keys'
            json.loads(text,object_pairs_hook=json_pairs,parse_constant=reject_special_float,parse_float=json_floating)
        elif kind=='yaml':
            return yaml_check(text,backends)
        elif kind in SHELL:
            return shell_check(kind,text,backends)
        else:
            return ('unavailable',diagnostic('MR_CI_STATIC_UNAVAILABLE','No approved parser for the selected file or shebang.'))
    except (SyntaxError,json.JSONDecodeError) as exc:
        return ('failed',diagnostic('MR_CI_STATIC_SYNTAX',exc.msg,getattr(exc,'lineno',None),
                                    getattr(exc,'offset',getattr(exc,'colno',None))))
    except StrictJSON as exc:
        return ('failed',diagnostic('MR_CI_STATIC_SYNTAX',str(exc)))
    except (ValueError,RecursionError,OverflowError):
        return ('failed',diagnostic('MR_CI_STATIC_LIMIT','Syntax parser rejected an out-of-bounds input value.'))
    return (None,None)


def scan(workspace,paths,baseline=None):
    need(type(paths) is list and 1<=len(paths)<=128 and all(type(p) is str for p in paths)
         and len(paths)==len(set(paths)),'Expected unique explicitly scoped source paths.')
    baseline={} if baseline is None else baseline
    need(type(baseline) is dict and len(baseline)<=128 and
         all(type(k) is str and type(v) is str and PIN.fullmatch(v) for k,v in baseline.items()),
         'Invalid path-to-SHA-256 baseline.')
    for path in sorted(set(paths)|baseline.keys()):
        address(path)
    rows,backends,total=[],{},0
    for path in sorted(paths):
        item={'path':path,'sha256':None,'language':None,'status':'failed','diagnostics':[]}
        rows.append(item)
        try:
            raw=workspace.read(path,FILE_LIMIT)[0]
        except FileNotFoundError:
            item['diagnostics']=[diagnostic('MR_CI_STATIC_MISSING','Scoped source file was not found.')]
            continue
        except Fault as exc:
            item['diagnostics']=[diagnostic(exc.data['code'],exc.data['message'])]
            continue
        total+=len(raw)
        need(total<=TOTAL_LIMIT,'Scoped files exceed the aggregate read budget.')
        item['sha256']=sha256(raw).hexdigest()
        if baseline.get(path)==item['sha256']:
            item['status']='unchanged'
            continue
        try:
            text=raw.decode('utf-8')
        except UnicodeDecodeError:
            item['diagnostics']=[diagnostic('MR_CI_STATIC_ENCODING','Source is not valid UTF-8.')]
            continue
        item['language']=kind=language(path,text)
        diags=formatting(text)
        if '\x00' in text:
            state,syn='failed',diagnostic('MR_CI_STATIC_SYNTAX','NUL byte is invalid in source text.')
        else:
            state,syn=syntax(kind,text.removeprefix('\ufeff'),backends)
        if syn:
            diags.insert(0,syn)
        item.update(status=state or ('failed' if diags else 'passed'),diagnostics=diags)
    counts={k:sum(row['status']==k for row in rows) for k in ('passed','failed','unavailable','unchanged')}
    return {'schema':VERSION,'ok':not counts['failed'] and not counts['unavailable'],
            'counts':counts,'backends':backends,'files':rows,
            'scope':'Explicit scoped paths; unchanged exact SHA baseline pins are not syntax or format attestations.'}


def run(workspace,spec):
    need(type(spec) is dict and {'paths'}<=spec.keys()<={'paths','baseline'},'Unexpected static scan input fields.')
    return scan(workspace,spec['paths'],spec.get('baseline'))
