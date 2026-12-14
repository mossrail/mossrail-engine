"""MCP 2025-11-25 tools-only stdio adapter with a fixed local workspace."""
import json

MCP_VERSION='2025-11-25'

DESCRIPTION={
    'npc.plan':'Compute a bounded deterministic Boolean NPC plan from declarative facts, without execution or file writes.',
    'npc.apply_action':'Predict one declared action against refreshed facts; no world or file writes.',
    'mossrail.capabilities':'Discover the current local scene commands, field limits, and protocol.',
    'scene.inspect':'Get a compact scene summary and its exact SHA-256 revision, without embedded art.',
    'scene.query':'Filter and page nodes; returns only selected fields (no art blobs).',
    'scene.validate':'Check the native version-1 scene graph and its node-keyed sprite/track references.',
    'scene.apply':'Validate a batch of scene edits; requires exact scene revision. Use dry_run first.',
    'scene.ecs_plan':'Preview local transform and parent edits from an ECS authoring snapshot; never writes the scene.',
    'scene.physics_preview':'Replay one native rigid-2d probe against this exact scene revision; never writes.',
    'scene.diff':'Compare a retained revision to the current scene; returns paged node changes without embedded media.',
    'scene.watch':'Wait up to five seconds for the current scene bytes to change after a revision.',
    'scene.audit':'Read-only scene journal verification: retained snapshot hashes, history gaps, tip mismatch and pending status.',
    'scene.history':'List compact committed receipts and whether interrupted work is pending.',
    'scene.revert':'Restore one committed change if its exact result is still current. This creates a new receipt.',
}
FIELDS={
    'path':{'type':'string','minLength':1,'maxLength':512,'description':'Relative path within the pinned workspace'},
    'snapshot':{'type':'string','minLength':1,'maxLength':512,'description':'Workspace-relative authoring ECS snapshot.'},
    'contains':{'type':'string','maxLength':128},
    'parent':{'type':'string','maxLength':128}, 'roots':{'type':'boolean'},
    'has':{'enum':['sprite','motion','collider2d']},
    'fields':{'type':'array','minItems':1,'uniqueItems':True,
              'items':{'enum':['id','parent','local','world','has_sprite','has_motion','collider2d','collider2d_world']}},
    'limit':{'type':'integer','minimum':1,'maximum':100},
    'offset':{'type':'integer','minimum':0,'maximum':16384},
    'expected_revision':{'type':'string','pattern':'^[0-9a-f]{64}$'},
    'actor':{'type':'string','maxLength':96},
    'transaction':{'type':'string','pattern':'^[0-9]{20}-[a-f0-9]{16}$'},
    'dry_run':{'type':'boolean'},
    'request':{'type':'object'},
    'after_revision':{'type':'string','pattern':'^[0-9a-f]{64}$'},
    'timeout_ms':{'type':'integer','minimum':0,'maximum':5000},
    'base_revision':{'type':'string','pattern':'^[0-9a-f]{64}$'},
    'kind':{'enum':['added','removed','changed']},
    'probe':{'type':'object','required':['box','velocity'],'additionalProperties':False,'properties':{
       'box':{'type':'array','minItems':4,'maxItems':4,'items':{'type':'number'}},
       'velocity':{'type':'array','minItems':2,'maxItems':2,'items':{'type':'number'}},
       'layer':{'type':'integer','minimum':1,'maximum':4294967295},
       'mask':{'type':'integer','minimum':0,'maximum':4294967295},
       'ticks':{'type':'integer','minimum':1,'maximum':120},
    }},
}


class Adapter:
    def __init__(self,workspace,methods,dispatch,encode,fault,error,schema):
        self.workspace=workspace
        self.dispatch=dispatch
        self.encode=encode
        self.fault=fault
        self.error=error
        self.state='new'
        self.mapping={}
        self.tools=[]
        for method,(keys,required,effect) in methods.items():
            if workspace.read_only and method=='scene.revert': continue
            dry=workspace.read_only and method=='scene.apply'
            name='scene_plan' if dry else method.replace('.','_')
            self.mapping[name]=(method,dry)
            fields={k:{**FIELDS[k]} for k in keys if k in FIELDS and not (dry and k=='dry_run')}
            if method=='scene.diff':
                fields['fields']={'type':'array','uniqueItems':True,'minItems':1,'items':{'enum':[
                    'parent','local','world','collider2d','collider2d_world','sprite_digest','track_digest','other_digest']}}
                fields['offset']={'type':'integer','minimum':0,'maximum':32768}
            if method=='scene.audit':fields['offset']={'type':'integer','minimum':0,'maximum':256}
            if 'operations' in keys:
                fields['operations']={k:v for k,v in schema.items() if k not in ('$schema','$id','title')}
            props={'type':'object','properties':fields,'required':list(required),'additionalProperties':False}
            # References from inline operation schemas resolve against the tool input root.
            if 'operations' in fields:
                props['$defs']=fields['operations'].pop('$defs')
            desc='Validate a scene edit plan without writing any project file.' if dry else DESCRIPTION[method]
            spec={'name':name,'description':desc,'inputSchema':props,
                  'annotations':{'readOnlyHint':effect=='read' or dry}}
            if effect=='write' and not dry:
                spec['annotations']['destructiveHint']=True
            self.tools.append(spec)

    def entry(self,req):
        if not isinstance(req,dict) or req.get('jsonrpc')!='2.0' or not isinstance(req.get('method'),str):
            return self.error(None,-32600,'Invalid Request')
        method=req['method'];params=req.get('params',{})
        if 'id' not in req:
            if method=='notifications/initialized' and self.state=='initializing':
                self.state='ready'
            return None
        id=req['id']
        if type(id) not in (int,str) or isinstance(id,str) and (len(id)>128 or any(0xd800<=ord(c)<=0xdfff for c in id)):
            return self.error(None,-32600,'Invalid Request')
        def ok(result): return {'jsonrpc':'2.0','id':id,'result':result}
        def err(status,message): return self.error(id,status,message)
        if not isinstance(params,dict):return err(-32602,'Invalid params')
        if method=='ping':return ok({})
        if method=='initialize':
            if self.state!='new':return err(-32600,'Already initialized')
            if (not isinstance(params.get('protocolVersion'),str) or
                not isinstance(params.get('clientInfo'),dict) or
                not isinstance(params.get('capabilities'),dict)):return err(-32602,'Invalid initialization')
            self.state='initializing'
            return ok({'protocolVersion':MCP_VERSION,'capabilities':{'tools':{'listChanged':False}},
                       'serverInfo':{'name':'mossrail','title':'Mossrail Engine','version':'0.1.0'},
                       'instructions':'Use inspect to get the exact scene revision before planning edits.'})
        if self.state!='ready':return err(-32000,'Initialize the session first')
        if method=='tools/list':
            if 'cursor' in params:return err(-32602,'Invalid cursor')
            return ok({'tools':self.tools})
        if method!='tools/call':return err(-32601,'Method not found')
        name=params.get('name')
        if not isinstance(name,str) or name not in self.mapping:return err(-32602,'Unknown tool')
        internal,dry=self.mapping[name]
        args=params.get('arguments',{})
        if not isinstance(args,dict):return err(-32602,'arguments must be an object')
        if dry:
            if 'dry_run' in args:return err(-32602,'scene_plan is always read-only')
            args={**args,'dry_run':True}
        try:
            data=self.dispatch(self.workspace,internal,args)
            return ok({'content':[{'type':'text','text':self.encode(data).decode().rstrip('\n')}],
                       'structuredContent':data,'isError':False})
        except Exception as e:
            data={'ok':False,'diagnostics':[self.fault(e)]}
            return ok({'content':[{'type':'text','text':self.encode(data).decode().rstrip('\n')}],
                       'structuredContent':data,'isError':True})
