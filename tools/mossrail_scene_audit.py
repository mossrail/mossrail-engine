"""Bounded, read-only journal verification and semantic scene diffs."""
import hashlib
import json
import os
import re

from mossrail_document import STATE_LIMIT, Fault, TX, actor_label, decode, fail, read_at, revision, sha


def digest(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,separators=(',',':'),
                                     sort_keys=True,allow_nan=False).encode()).hexdigest()


def journal_rows(folder, path, verify_snapshots):
    names=sorted(n for n in os.listdir(folder) if re.fullmatch(r'r-[0-9]{20}-[a-f0-9]{16}\.json',n))
    if len(names)>256:
        fail('MR_JOURNAL_LIMIT','Journal contains more than 256 receipts.')
    receipts=[];gaps=[];used=0
    for index,name in enumerate(names):
        tx=name[2:-5]
        try:row=decode(read_at(folder,name,16384,True)[0])
        except FileNotFoundError:fail('MR_JOURNAL','A receipt disappeared while reading.',transaction=tx)
        if (not isinstance(row,dict) or set(row)!={'schema','transaction','path','before','after','actor','operations','reverts'} or
            type(row['schema']) is not int or row['schema']!=1 or row['transaction']!=tx or row['path']!=path or
            type(row['operations']) is not int or not 0<=row['operations']<=256 or
            (row['reverts'] is not None and (not isinstance(row['reverts'],str) or not TX.fullmatch(row['reverts'])))):
            fail('MR_JOURNAL','Invalid receipt structure.',transaction=tx)
        try:
            revision(row['before']);revision(row['after']);actor_label(row['actor'])
        except Fault:
            fail('MR_JOURNAL','Invalid receipt revision or actor.',transaction=tx)
        # Revert receipts restore a previous snapshot. Require the target to
        # exist and cross-check both sides even if an external change occurred.
        if row['reverts'] is not None:
            target=next((x for x in receipts if x['transaction']==row['reverts']),None)
            if not target or row['operations']!=0 or row['after']!=target['before'] or row['before']!=target['after']:
                fail('MR_JOURNAL','Invalid reference on a revert receipt.',transaction=tx)
        elif row['operations']==0 or row['before']==row['after']:
            fail('MR_JOURNAL','Receipt does not describe a committed edit.',transaction=tx)
        if index and receipts[-1]['after']!=row['before']:
            gaps.append({'previous':receipts[-1]['transaction'],'next':tx})
        if verify_snapshots:
            raw=verified_snapshot(folder,row)
            used+=len(raw)
            if used>STATE_LIMIT:fail('MR_JOURNAL_LIMIT','Journal snapshots exceed the byte budget.')
        receipts.append(row)
    return receipts,gaps,used


def verified_snapshot(folder,row):
    tx=row['transaction']
    try:
        raw=read_at(folder,'b-'+tx+'.json',private_link=True)[0]
    except FileNotFoundError:
        fail('MR_JOURNAL','Snapshot for committed transaction is missing.',transaction=tx)
    if sha(raw)!=row['before']:
        fail('MR_JOURNAL','Snapshot hash does not match the receipt.',transaction=tx)
    return raw


def projection(doc, world):
    visual=doc.get('visual',{})
    sprites=visual.get('sprites',{});motion=visual.get('motion',{});tracks=motion.get('tracks',{})
    result={}
    for n,w in zip(doc['nodes'],world):
        id=w['id']
        local=n.get('local',{})
        result[id]={
           'parent':w['parent'],
           'local':{'position':local.get('position',[0,0]),'rotation_degrees':local.get('rotation_degrees',0),
                    'scale':local.get('scale',[1,1])},
           'world':w['world'],
           'collider2d':None if 'collider2d' not in n else {'box':n['collider2d']['box'],
                       'layer':n['collider2d'].get('layer',1),'mask':n['collider2d'].get('mask',0xffffffff)},
           'collider2d_world':w.get('collider2d_world'),
           'sprite_digest':digest(sprites[id]) if id in sprites else None,
           'track_digest':digest(tracks[id]) if id in tracks else None,
           'other_digest':digest({k:v for k,v in n.items() if k not in {'id','parent','local','collider2d'}}),
        }
    settings={
        'node_order':digest(list(result)),
        'visual_settings':digest({k:v for k,v in visual.items() if k not in {'sprites','motion'}}),
        'motion_settings':digest({k:v for k,v in motion.items() if k!='tracks'}),
        'document_metadata':digest({k:v for k,v in doc.items() if k not in {'version','nodes','visual'}}),
    }
    return result,settings


def diff(base, head, kind, contains, fields, limit, offset):
    left,ls=base;right,rs=head
    names=sorted(set(left)|set(right))
    counts={'added':0,'removed':0,'changed':0}
    rows=[]
    for key in names:
        if key not in left:
            event='added';changed={k:{'after':right[key][k]} for k in fields}
        elif key not in right:
            event='removed';changed={k:{'before':left[key][k]} for k in fields}
        else:
            changed={k:{'before':left[key][k],'after':right[key][k]} for k in fields if left[key][k]!=right[key][k]}
            if not changed:continue
            event='changed'
        counts[event]+=1
        if (not kind or kind==event) and contains.casefold() in key.casefold():
            rows.append({'id':key,'kind':event,'fields':changed})
    next_offset=offset+limit if offset+limit<len(rows) else None
    return {'counts':counts,'settings':{k:{'before':ls[k],'after':rs[k]} for k in ls if ls[k]!=rs[k]},
            'rows':rows[offset:offset+limit],'total':len(rows),'next_offset':next_offset}
