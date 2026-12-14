"""Reproducible content IDs for explicit Mossrail build inputs and outputs."""
import hashlib,json,os,stat
from pathlib import Path
from asset_inventory import InventoryError,descend,file_fd,project_root,relparts,snapshot
from mossrail_document import Fault

NATIVE=('core','graphics','audio','physics','navigation','parsers','templates','cli','author','game')
INCLUDE=('Makefile',*NATIVE,'third_party','tests/runtime_ecs.cpp','fixtures/build-system/freestanding-probe.cpp')
OMIT=frozenset({'build','.git','__pycache__','.cache'})
SUFFIXES=frozenset({'.c','.cc','.cpp','.cxx','.h','.hh','.hpp','.hxx','.ipp','.inl','.inc'})
MAX_FILES=8192
MAX_FILE=128*1024*1024
MAX_TOTAL=384*1024*1024

def need(ok,msg):
    if not ok: raise Fault('MR_BUILD_IDENTITY',msg)

def encode(obj):
    return json.dumps(obj,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def identified(parent,name,expected,remaining):
    with file_fd(parent,name,expected) as (fd,info):
        size=info.st_size;need(0<=size<=min(MAX_FILE,remaining),'Build identity exceeds its byte budget.')
        digest=hashlib.sha256()
        left=size
        while left:
            chunk=os.read(fd,min(left,256*1024));need(chunk,'Build input changed while hashing.')
            digest.update(chunk);left-=len(chunk)
        need(not os.read(fd,1) and snapshot(os.fstat(fd))==snapshot(info),'Build input changed while hashing.')
    return {'bytes':size,'sha256':digest.hexdigest()}

def file_identity(path):
    path=Path(path)
    try:
        with project_root(path.parent) as parent: return identified(parent,path.name,None,MAX_FILE)
    except (OSError,InventoryError) as exc:
        raise Fault('MR_BUILD_IDENTITY','Cannot read build input or artifact without following links.') from exc

def fingerprint(root,*,include=None,exclude=()):
    default=include is None;include=INCLUDE if default else include
    need(type(include) in (list,tuple) and 1<=len(include)<=128 and type(exclude) in (list,tuple)
         and len(exclude)<=128,'Expected bounded build input selection.')
    records={};bytes_total=inspected=0
    try:
        paths=[tuple(relparts(p)) for p in include];omitted={tuple(relparts(p)) for p in exclude}
        need(len(set(paths))==len(paths) and not any(x!=y and x==y[:len(x)] for x in paths for y in paths),
             'Build input selection has overlapping paths.')
        def visit(parent,parts,filter_source,required=False):
            nonlocal bytes_total,inspected
            if parts in omitted or parts[-1] in OMIT:
                need(not required,'Generated paths cannot be input.');return
            inspected+=1;need(inspected<=2*MAX_FILES and len(parts)<=20,'Build input exceeds structure budget.')
            name=parts[-1];info=os.stat(name,dir_fd=parent,follow_symlinks=False)
            if stat.S_ISREG(info.st_mode):
                if filter_source and Path(name).suffix not in SUFFIXES:return
                need(len(records)<MAX_FILES,'Too many build inputs.')
                row=identified(parent,name,info,MAX_TOTAL-bytes_total);records['/'.join(parts)]=row;bytes_total+=row['bytes']
            elif stat.S_ISDIR(info.st_mode):
                with descend(parent,[name]) as child:
                    need(snapshot(os.fstat(child))==snapshot(info),'Build source directory changed.')
                    with os.scandir(child) as entries:
                        for entry in entries:
                            if entry.name not in OMIT:
                                relparts(entry.name);visit(child,(*parts,entry.name),filter_source)
                    need(snapshot(os.fstat(child))==snapshot(info) and
                         snapshot(os.stat(name,dir_fd=parent,follow_symlinks=False))==snapshot(info),
                         'Build source directory changed.')
            else: raise Fault('MR_BUILD_IDENTITY','Links and special files are not build inputs.')
        with project_root(root) as base:
            for selected in paths:
                with descend(base,list(selected[:-1])) as fd:
                    visit(fd,selected,default and selected[0] in NATIVE,required=True)
        need(records,'Build inputs are empty.')
        return {'sha256':hashlib.sha256(b'MOSSRAIL-BUILD-SOURCE-V1\0'+encode(records)).hexdigest(),'files':len(records),'bytes':bytes_total}
    except (OSError,InventoryError) as exc:
        raise Fault('MR_BUILD_IDENTITY','Cannot safely read selected build inputs.') from exc

def compare(left,right):
    fields=('source_sha256','dependencies','artifacts')
    for row in (left,right):
        need(type(row) is dict and all(key in row for key in fields)
             and type(row['source_sha256']) is str and len(row['source_sha256'])==64
             and all(c in '0123456789abcdef' for c in row['source_sha256'])
             and type(row['dependencies']) is dict and type(row['artifacts']) is dict and row['artifacts'],
             'Expected reports with source, dependencies and artifact content.')
    try: mismatches=[key for key in fields if encode(left[key])!=encode(right[key])]
    except (TypeError,ValueError,RecursionError) as exc:
        raise Fault('MR_BUILD_IDENTITY','Build reports must be finite JSON.') from exc
    return {'reproducible':not mismatches,'equal':not mismatches,'mismatches':mismatches}
