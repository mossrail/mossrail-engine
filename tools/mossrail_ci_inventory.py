"""Offline declared build inventory, scoped export policy and SBOM receipt."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

from asset_inventory import InventoryError,descend,file_fd,project_root,relparts
from mossrail_document import Fault
from scene_dependencies import strict_json

SCHEMA='mossrail.ci-dependencies/v1'
REPORT='mossrail.ci-inventory/v1'
ID=re.compile(r'[a-z][a-z0-9-]{0,63}\Z')
VERSION=re.compile(r'[A-Za-z0-9.+:~_-]{1,96}\Z')
ALLOWED={'MIT','Zlib','BSD-2-Clause','BSD-3-Clause','Apache-2.0','CC0-1.0','CC-BY-4.0'}
ROLES={'source','vendored','runtime-link','build-tool','tool-runtime','optional-host','asset'}
PACKAGES=frozenset(('zlib1g-dev','libc6-dev','libstdc++-14-dev','g++','make','python3','python3-pil',
                    'libegl1','libgl1','libsdl2-2.0-0'))
CAP=16*1024
FIELDS={'id','name','role','license','notice','source','package','required','asset_paths'}
VENDOR={'nlohmann-json':('NLOHMANN_JSON_VERSION_MAJOR','NLOHMANN_JSON_VERSION_MINOR','NLOHMANN_JSON_VERSION_PATCH'),
        'tomlplusplus':('TOML_LIB_MAJOR','TOML_LIB_MINOR','TOML_LIB_PATCH')}
REFERENCES={'reference-corpus','references/external','research/source-references'}


def need(ok,msg):
    if not ok:
        raise Fault('MR_CI_INVENTORY',msg)


def read(root,path,limit):
    parts=relparts(path)
    if hasattr(root,'read'):
        return root.read(path,limit)[0]
    with project_root(root) as fd, descend(fd,parts[:-1]) as parent, file_fd(parent,parts[-1]) as (f,s):
        need(0<s.st_size<=limit,'Inventory evidence exceeds its read bounds.')
        blocks=[]
        count=0
        while chunk:=os.read(f,min(256*1024,limit+1-count)):
            blocks.append(chunk);count+=len(chunk)
            need(count<=limit,'Inventory evidence exceeds its read bounds.')
        need(count==s.st_size,'Inventory evidence changed while reading.')
        return b''.join(blocks)


def _packages():
    exe=Path('/usr/bin/dpkg-query')
    if not exe.is_file():
        return {},'unavailable'
    fmt='${Package}\t${Version}\t${db:Status-Status}\\n'
    try:
        with tempfile.TemporaryFile() as output:
            result=subprocess.run(['/usr/bin/prlimit','--fsize='+str(CAP),'--',str(exe),'-W',
                                   '--showformat='+fmt,*sorted(PACKAGES)],stdin=subprocess.DEVNULL,
                                  stdout=output,stderr=subprocess.DEVNULL,timeout=4,
                                  env={'PATH':os.defpath,'LC_ALL':'C'},check=False)
            output.seek(0)
            raw=output.read(CAP+1)
        if result.returncode not in (0,1) or len(raw)>CAP:
            return {},'failed'
        observed={}
        for line in raw.decode('ascii').splitlines():
            pkg,version,status=line.split('\t')
            if pkg in PACKAGES and status=='installed' and VERSION.fullmatch(version):
                # Architecture duplicates are reported only if versions agree.
                observed.setdefault(pkg,set()).add(version)
        return {k:next(iter(v)) for k,v in observed.items() if len(v)==1},'queried'
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return {},'failed'


def source_version(ident,data):
    if ident=='mossrail':
        found=re.search(rb'pixel-engine ([0-9]+\.[0-9]+\.[0-9]+)',data)
        return found[1].decode('ascii') if found else None
    if ident not in VENDOR:
        return None
    parts=[]
    for macro in VENDOR[ident]:
        found=re.search(rb'#define\s+'+macro.encode('ascii')+rb'\s+([0-9]{1,5})\b',data)
        if not found:
            return None
        parts.append(found[1].decode('ascii'))
    return '.'.join(parts)


def selected(path,prefix):
    return path==prefix or path.startswith(prefix+'/')


def inventory(root, *, manifest='fixtures/ci/dependencies.json', exported_paths=()):
    """Host dpkg results are observations, not proof of linkage or complete licensing."""
    try:
        raw=read(root,manifest,64*1024)
        doc=strict_json(raw)
        need(type(doc) is dict and set(doc)=={'schema','components','excluded_reference_roots'} and
             doc['schema']==SCHEMA and type(doc['components']) is list and 1<=len(doc['components'])<=64
             and type(doc['excluded_reference_roots']) is list and
             all(type(p) is str for p in doc['excluded_reference_roots']) and
             set(doc['excluded_reference_roots'])==REFERENCES,'Invalid inventory manifest.')
        need(type(exported_paths) in (list,tuple) and len(exported_paths)<=16384,
             'Expected bounded, workspace-relative actual file entries.')
        exports=set()
        for path in exported_paths:
            relparts(path)
            exports.add(path)
        forbidden=sorted(p for p in exports if any(selected(p,r) for r in REFERENCES))
        packages,observation=_packages()
        rows=[]
        ids=set()
        pending=[]
        denied=[]
        assets=[]
        bom=[]
        for c in doc['components']:
            need(type(c) is dict and c.keys()==FIELDS,'Unexpected inventory component fields.')
            ident,name,role,license_,notice,src,pkg,req,scope=(c[k] for k in (
                'id','name','role','license','notice','source','package','required','asset_paths'))
            need(type(ident) is str and ID.fullmatch(ident) and ident not in ids and
                 type(name) is str and name.isprintable() and 1<=len(name)<=128 and type(role) is str and role in ROLES
                 and (license_ is None or type(license_) is str and VERSION.fullmatch(license_))
                 and (notice is None or type(notice) is str) and (src is None or type(src) is str)
                 and (pkg is None or type(pkg) is str and pkg in PACKAGES) and not (pkg and src)
                 and type(req) is bool and type(scope) is list and len(scope)<=32 and
                 (role=='asset')==bool(scope),'Invalid inventory component.')
            ids.add(ident)
            for p in scope:
                relparts(p)
            hits=sum(any(selected(p,prefix) for prefix in scope) for p in exports) if scope else 0
            if hits:
                assets.append({'component':ident,'entries':hits,'license_declared':license_})
            evidence={}
            if notice is not None:
                signal=read(root,notice,256*1024)
                evidence['notice']={'path':notice,'sha256':hashlib.sha256(signal).hexdigest()}
            version=None
            if src is not None:
                signal=read(root,src,3*1024*1024)
                evidence['source']={'path':src,'sha256':hashlib.sha256(signal).hexdigest()}
                version=source_version(ident,signal)
            if pkg is not None:
                version=packages.get(pkg)
                evidence['host_package']={'package':pkg,'status':'observed_installed' if version else 'not_observed',
                                          'release_linkage_verified':False}
            status='declared_allowed' if license_ in ALLOWED and notice else 'pending_license_evidence'
            if license_ is not None and license_ not in ALLOWED:
                status='outside_approved_allowlist'
            if (req or hits) and status=='outside_approved_allowlist':
                denied.append(ident)
            elif (req or hits) and status!='declared_allowed':
                pending.append({'component':ident,'reason':'license_not_verified'})
            if req and version is None:
                pending.append({'component':ident,'reason':'version_not_observed'})
            rows.append({'id':ident,'name':name,'role':role,'license_declared':license_,'version':version,
                         'required':req,'license_status':status,'evidence':evidence})
            item={'type':'application' if role=='source' else 'file' if role=='asset' else
                           'framework' if role in ('build-tool','tool-runtime') else 'library',
                  'bom-ref':ident,'name':name,'properties':[{'name':'mossrail:role','value':role},
                                   {'name':'mossrail:license-status','value':status}]}
            if version: item['version']=version
            if license_: item['licenses']=[{'license':{'id':license_}}] if license_ in ALLOWED else [{'license':{'name':license_}}]
            if 'source' in evidence: item['hashes']=[{'alg':'SHA-256','content':evidence['source']['sha256']}]
            bom.append(item)
        need({'mossrail',*VENDOR}<=ids,'Inventory lost required source and vendored rows.')
    except (InventoryError,OSError,ValueError,TypeError,RecursionError) as exc:
        raise Fault('MR_CI_INVENTORY','Could not read or verify the local inventory inputs.') from exc
    return {'schema':REPORT,'manifest_sha256':hashlib.sha256(raw).hexdigest(),'components':rows,
            'sbom':{'bomFormat':'CycloneDX','specVersion':'1.5','version':1,'components':bom},
            'host_package_query':observation,'offline':True,'transitive_complete':False,
            'credential_scan_performed':False,'excluded_reference_roots':sorted(REFERENCES),
            'export_policy':{'checked_entries':len(exports),'reference_entries_present':forbidden,
                             'asset_components':assets,'denied_components':denied,'pending_review':pending,
                             'release_ready':not forbidden and not denied and not pending}}
