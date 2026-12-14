"""Compile typed data to fixed GLSL ES/core without source interpolation."""
import re
import struct
from mossrail_document import Fault

IDENT=re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,47}\Z')
LIB={'pulse':'mossrail-lib-pulse/v1','checker':'mossrail-lib-checker/v1'}
ARITY={'scalar':0,'color':0,'tint':0,'texture':0,'add':2,'mul':2,'mix':3,'saturate':1,'pulse':2,'checker':2}

def need(ok,message):
    if not ok:
        raise Fault('MR_SHADER_GRAPH',message)

def name(x):
    return type(x) is str and IDENT.fullmatch(x) is not None

def literal(x):
    need(type(x) in (int,float) and 0<=x<=1,'Shader constants must be numbers in 0..1.')
    f=struct.unpack('>f',struct.pack('>f',x))[0]
    s=format(f,'.9g')
    return s if '.' in s or 'e' in s else s+'.0'

def compile_graph(graph,target,includes):
    need(target in ('gles','desktop'),'Unsupported GLSL target.')
    need(type(includes) is dict and all(k in LIB and LIB[k]==v for k,v in includes.items()),
         'Shader includes require approved built-in names and versions.')
    need(type(graph) is dict and set(graph)=={'nodes','output'} and name(graph['output'])
         and type(graph['nodes']) is list and 1<=len(graph['nodes'])<=64,
         'Expected bounded shader graph and explicit output.')
    rows={}
    for row in graph['nodes']:
        op=row.get('op') if type(row) is dict else None
        need(type(op) is str and op in ARITY,'Unknown shader graph operation.')
        keys={'id','op','args'}|({'value'} if op in ('scalar','color') else set())
        need(set(row)==keys and name(row['id']) and row['id'] not in rows
             and type(row['args']) is list and len(row['args'])==ARITY[op] and all(map(name,row['args'])),
             'Invalid node fields or arguments.')
        need(op not in LIB or op in includes,'Shader operation needs its declared built-in include.')
        rows[row['id']]=row
    lines=[]; built={}; active=set(); used=set()

    def visit(key):
        need(key in rows and key not in active,'Shader graph has a missing reference or cycle.')
        if key in built:
            return built[key]
        active.add(key)
        row=rows[key];op=row['op']
        args=[visit(a) for a in row['args']]
        types=[t for t,_ in args];ref=[v for _,v in args]
        typ='vec4'
        if op=='scalar':
            typ,x='float',literal(row['value'])
        elif op=='color':
            need(type(row['value']) is list and len(row['value'])==4,'Color needs four RGBA channels.')
            x='vec4('+','.join(map(literal,row['value']))+')'
        elif op=='tint':
            x='tint'
        elif op=='texture':
            x='texture(tex,uv)'
        elif op in ('add','mul'):
            need(types[0]==types[1] or op=='mul','Add requires operands of the same type.')
            typ='vec4' if 'vec4' in types else 'float'
            x=ref[0]+('+' if op=='add' else '*')+ref[1]
        elif op=='mix':
            need(types==['vec4','vec4','float'],'Mix requires colors and a fraction.')
            x='mix('+','.join(ref)+')'
        elif op=='saturate':
            typ,x=types[0],f'clamp({ref[0]},0.0,1.0)'
        else:
            need(types==['vec4','vec4'],'Built-in texture function requires colors.')
            x=f'mr_{op}('+','.join(ref)+',uv)';used.add(op)
        value=f'mr_n{len(lines)}'
        lines.append(f'  {typ} {value} = {x};')
        built[key]=(typ,value)
        active.remove(key)
        return built[key]

    typ,output=visit(graph['output'])
    need(typ=='vec4','Shader output must be a vec4 color.')
    for key in sorted(rows):
        visit(key)
    head='#version 300 es\nprecision highp float;\n' if target=='gles' else '#version 430 core\n'
    vert=head+'''out vec2 uv;
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  uv = p; gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
'''
    libs={'pulse':'vec4 mr_pulse(vec4 a,vec4 b,vec2 u){return mix(a,b,0.5+0.5*cos(6.2831853*u.x));}\n',
          'checker':'vec4 mr_checker(vec4 a,vec4 b,vec2 u){vec2 i=floor(u*8.0);return mix(a,b,mod(i.x+i.y,2.0));}\n'}
    frag=(head+'in vec2 uv;\nlayout(std140) uniform Material { vec4 tint; };\n'
          'uniform sampler2D tex;\nout vec4 outColor;\n'+''.join(libs[k] for k in sorted(used))
          +'void main(){\n'+'\n'.join(lines)+f'\n  outColor = {output};\n'+'}\n')
    return {'vertex':vert,'fragment':frag}
