"""Numerical fog, exposure and encoding of lighting values, not game art."""
import math

def fog(color,sample,camera,recipe,ambient):
    depth=recipe['density']*math.dist(sample['pos'],camera['pos'])/recipe['steps']
    step=math.exp(-depth)
    opacity=-math.expm1(-depth)
    trans,scatter=1.,0.
    for _ in range(recipe['steps']):
        scatter+=trans*opacity
        trans*=step
    return {'rgb':[x*trans+t*a*scatter for x,t,a in zip(color,recipe['color'],ambient)],
            'transmittance':trans,'steps':recipe['steps']}

def tone(colors,exposure):
    mean=math.fsum(.2126*r+.7152*g+.0722*b for r,g,b in colors)/len(colors)
    gain=exposure['value'] if exposure['mode']=='manual' else exposure['target']/mean if mean>=1e-30 else 10.
    gain=max(.1,min(10.,gain))
    def channel(n):
        v=gain*n/(1+gain*n)
        s=12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055
        return min(255,max(0,int(s*255+.5)))
    return {'exposure':gain,'pixels':[[channel(v) for v in c] for c in colors],'mean_luminance':mean}
