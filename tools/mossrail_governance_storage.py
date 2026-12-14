"""Read-only additive quota decisions over descriptor-checked local inventory."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import re
from mossrail_document import address,encode,fail
from scene_dependencies import ref_path
from asset_inventory import InventoryError

MAX_TOTAL=64*1024**2

def need(ok,code,msg):
    if not ok:fail('MR_GOVERNANCE_STORAGE_'+code,msg)

def entry(row):
    need(type(row) is dict and row.keys()=={'path','sha256'} and type(row['path']) is str
         and type(row['sha256']) is str and re.fullmatch('[0-9a-f]{64}',row['sha256']),
         'SCHEMA','Expected a pinned workspace file.')
    address(row['path'])
    try: ref_path(row['path'])
    except InventoryError: fail('MR_GOVERNANCE_STORAGE_PATH','Quota input is outside the allowed inventory.')
    return row['path'],row['sha256']

def run(root,spec):
    required={'project','existing','incoming','max_bytes','max_files'}
    need(type(spec) is dict and required<=spec.keys()<=required|{'stage_probe'} and
         type(spec.get('stage_probe',False)) is bool,'SCHEMA','Expected exact quota plan.')
    project,a,b,byte_limit,file_limit=(spec[k] for k in ('project','existing','incoming','max_bytes','max_files'))
    need(type(project) is str and re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}',project)
         and type(a) is list and type(b) is list and len(a)+len(b)<=256
         and type(byte_limit) is int and 0<=byte_limit<=MAX_TOTAL and type(file_limit) is int and 0<=file_limit<=256,
         'SCHEMA','Invalid project, inventory, or quota bound.')
    groups={'existing':sorted(map(entry,a)),'incoming':sorted(map(entry,b))}
    paths=[p for vals in groups.values() for p,_ in vals]
    need(len(paths)==len(set(paths)),'OVERLAP','Additive quota evidence cannot count a file twice.')
    evidence={};totals={};used=0
    for label,vals in groups.items():
        start=used; rows=[]
        for p,expected in vals:
            try: raw,_=root.read(p,min(8*1024**2,MAX_TOTAL-used))
            except OSError: fail('MR_GOVERNANCE_STORAGE_PATH','Cannot securely open quota evidence.')
            pin=sha256(raw).hexdigest()
            need(pin==expected,'PIN','Measured bytes do not match the inventory pin.')
            used+=len(raw)
            rows.append([p,len(raw),pin])
        evidence[label]=rows
        totals[label]={'files':len(vals),'bytes':used-start}
    totals['projected']={'files':len(paths),'bytes':used}
    violations=[m for m,limit in [('bytes',byte_limit),('files',file_limit)] if totals['projected'][m]>limit]
    stage=None
    if spec.get('stage_probe',False):
        if violations:
            stage={'admitted':False,'files_written':0,'bytes_written':0,'temporary_verified':False}
        else:
            # Incoming data only; isolated temp names do not contain project paths or basename content.
            remaining=byte_limit-totals['existing']['bytes']
            written=0
            with TemporaryDirectory(prefix='mossrail-quota-stage-') as folder:
                directory=Path(folder)
                for i,(item,size,digest) in enumerate(evidence['incoming']):
                    data,_=root.read(item,min(8*1024**2,remaining))
                    need(len(data)==size and sha256(data).hexdigest()==digest and size<=remaining,
                         'PIN','Admitted inventory bytes changed before isolated staging.')
                    p=directory/str(i)
                    with p.open('xb') as stream:
                        stream.write(data)
                    need(p.stat().st_size==size and sha256(p.read_bytes()).hexdigest()==digest,
                         'STAGE','Temporary stage does not match its verified evidence.')
                    written+=size
                    remaining-=size
            stage={'admitted':True,'files_written':len(evidence['incoming']),
                   'bytes_written':written,'temporary_verified':True}
    return {'schema':'mossrail.governance-storage/v1','project':project,
            'mode':'read-only-additive-preview','inventory_sha256':sha256(encode({'project':project,**evidence})).hexdigest(),
            'allowed':not violations,'violations':violations,'stage_probe':stage,'limits':{'bytes':byte_limit,'files':file_limit},**totals}
