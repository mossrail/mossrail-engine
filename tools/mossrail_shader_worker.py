"""Bounded-process Mesa worker for authored graph previews."""
import sys

from mossrail_document import Fault, decode, encode
from mossrail_shader_compute import compute
from mossrail_shader_preview import render

def main():
    try:
        job=decode(sys.stdin.buffer.read(1+256*1024))
        targets={}
        for target in ('gles','desktop'):
            sources=job['sources'][target]
            instances={}
            for p in job['instances']:
                instances[p['id']]=render(sources,target,p['tint'],p['texel'])
            c=job['compute']
            targets[target]={'instances':instances,
                             'compute':None if c is None else compute(target,c['samples'],c['scale'],c['bias'])}
        out={'ok':True,'targets':targets}
    except Fault as exc:
        out={'ok':False,'diagnostic':exc.data}
    sys.stdout.buffer.write(encode(out))

if __name__=='__main__':
    main()
