"""Inspect a bounded page, chosen source index and pinned artifact evidence."""
from hashlib import sha256
import os
from pathlib import Path
import re

from asset_inventory import InventoryError,descend
from mossrail_document import Fault,Workspace,address,decode,encode,fail
from mossrail_project_index import IndexErrorReport,ProjectIndex
from scene_dependencies import ref_path

def need(ok,msg):
    if not ok:fail('MR_ARCHITECTURE_INSPECTION',msg)

def path_of(p):
    address(p)
    return ref_path(p)

def list_page(root,path,offset,limit):
    items=[]; scanned=0
    with descend(root,path_of(path)) as directory,os.scandir(directory) as pages:
        for entry in pages:
            scanned+=1
            need(scanned<=256,'Directory exceeds one-level scan budget.')
            if entry.name.startswith('.'):
                continue
            try:path_of(path+'/'+entry.name)
            except (Fault,InventoryError):continue
            if entry.is_dir(follow_symlinks=False):
                items.append({'name':entry.name,'type':'directory'})
            elif entry.is_file(follow_symlinks=False) and entry.stat(follow_symlinks=False).st_nlink==1:
                items.append({'name':entry.name,'type':'file'})
    items.sort(key=lambda r:r['name'])
    return {'total':len(items),'scanned':scanned,'offset':offset,'limit':limit,
            'next_offset':offset+limit if offset+limit<len(items) else None,'rows':items[offset:offset+limit]}

def run(root,s):
    if not isinstance(root,Workspace):
        p=Path(root)
        with Workspace(p,p/'build/engine',read_only=True) as w:
            return run(w,s)
    need(type(s) is dict and s.keys()=={'sources','query','artifacts','directory'},'Expected exact inspection plan.')
    src,query,art=(s[k] for k in ('sources','query','artifacts'))
    need(type(src) is list and 1<=len(src)<=16 and all(type(p) is str for p in src)
         and len(set(src))==len(src) and type(art) is list and 1<=len(art)<=8
         and type(query) is dict and query.keys()=={'kind','contains','limit','offset'},'Invalid sources, artifacts or query.')
    offset,limit=query['offset'],query['limit']
    need(type(offset) is int and 0<=offset<=8192 and type(limit) is int and 1<=limit<=32,'Invalid directory or query page.')
    evidence=[];seen=set()
    try:
        for row in art:
            need(type(row) is dict and row.keys()=={'path','sha256','schema'} and type(row['path']) is str
                 and row['path'].endswith('.json') and row['path'] not in seen and type(row['sha256']) is str
                 and re.fullmatch(r'[a-f0-9]{64}',row['sha256']) and type(row['schema']) is str
                 and re.fullmatch(r'mossrail\.[a-z0-9][a-z0-9._-]{0,95}/v[1-9][0-9]{0,4}',row['schema']),
                 'Expected unique pinned versioned JSON artifacts.')
            path_of(row['path']);seen.add(row['path'])
        for p in src:path_of(p)
        directory=list_page(root.root,s['directory'],offset,limit)
        index=ProjectIndex(root.path,persistent_cache=False)
        indexed=index.refresh(src)
        page=index.query(**query,expected_revision=indexed['revision'])
        page['rows']=[{k:r[k] for k in ('id','kind','name','file','reference_count')} for r in page['rows']]
        for row in sorted(art,key=lambda r:r['path']):
            raw,_=root.read(row['path'],1024*1024)
            digest=sha256(raw).hexdigest()
            need(digest==row['sha256'],'Artifact differs from exact byte pin.')
            doc=decode(raw)
            need(type(doc) is dict and doc.get('schema')==row['schema'],'Artifact schema mismatch.')
            evidence.append({**row,'bytes':len(raw)})
    except (OSError,InventoryError,IndexErrorReport):fail('MR_ARCHITECTURE_INSPECTION','Selective inspection could not verify workspace evidence.')
    r={'schema':'mossrail.architecture-inspection/v1','index':indexed,'page':page,'directory':directory,
       'artifacts':evidence,'read_scope':{'index_sources':len(src),'artifact_reads':len(evidence),
                  'artifact_bytes':sum(row['bytes'] for row in evidence),'recursive_directory_walks':0}}
    return {**r,'receipt_sha256':sha256(encode(r)).hexdigest()}
