"""Specialized surface lobes shared by the world-space fragment shader and tests."""

import math

MODES = {"default": 0, "anisotropic": 1, "hair": 2, "cloth": 3, "skin": 4}

# Linear BRDF only. Caller multiplies by local/directional radiance and NdotL.
# Modes 1–3 replace the specular lobe; mode 4 replaces diffuse (surface only).
GLSL = b"""
const float MR_SURFACE_PI = 3.141592653589793;
vec3 mr_surface_unit(vec3 v) {
    return v * inversesqrt(max(dot(v,v),1e-24));
}
vec3 mr_surface_tangent(vec3 n,vec3 authored) {
    vec3 projected = authored - n*dot(n,authored);
    if(dot(projected,projected)<1e-12) {
        vec3 axis = abs(n.z)<0.9 ? vec3(0.,0.,1.) : vec3(0.,1.,0.);
        projected = cross(axis,n);
    }
    return mr_surface_unit(projected);
}
float mr_surface_lambda(vec3 w, vec3 t, vec3 b, float nw, vec2 a) {
    vec2 q = a*vec2(dot(w,t),dot(w,b));
    return 0.5*(sqrt(1.0+dot(q,q)/max(nw*nw,1e-12))-1.0);
}
vec3 mr_material_lobe(int mode,vec3 albedo,vec3 n,vec3 v,vec3 l,vec3 h,
                      vec3 tangent,float roughness,float metalness,float anisotropy) {
    if(mode<1 || mode>4) return vec3(0.0);
    n=mr_surface_unit(n); v=mr_surface_unit(v); l=mr_surface_unit(l); h=mr_surface_unit(h);
    float nl=clamp(dot(n,l),0.,1.), nv=clamp(dot(n,v),0.,1.);
    if(nl<=0.0 || nv<=0.0) return vec3(0.0);
    vec3 base=clamp(albedo,0.0,1.0);
    if(mode==4) {
        // Energy-balanced wrapped color in the lit hemisphere, no volume.
        vec3 width=vec3(0.60,0.32,0.13);
        return base * (1.0 + width*(2.0/3.0-nl)) / MR_SURFACE_PI;
    }
    float r=clamp(roughness,0.045,1.0), a=r*r;
    vec3 t=mr_surface_tangent(n,tangent);
    if(mode==2) {
        // Kajiya-Kay: lobe about the plane perpendicular to the fiber.
        float th=clamp(dot(t,h),-1.,1.);
        float fiber=sqrt(max(0.0,1.0-th*th)), power=max(1.0,2.0/a-2.0);
        return (vec3(0.06)+0.35*base) * ((power+2.0)/(8.0*MR_SURFACE_PI))
               * pow(fiber,power);
    }
    float nh=clamp(dot(n,h),0.,1.);
    if(mode==3) {
        // Charlie distribution with a simple fabric visibility approximation.
        float inverse=1.0/max(a,0.04), sine=sqrt(max(0.0,1.0-nh*nh));
        float d=(2.0+inverse)*pow(sine,inverse)/(2.0*MR_SURFACE_PI);
        float vis=1.0/max(4.0*(nl+nv-nl*nv),1e-6);
        return (vec3(0.08)+0.50*base)*(d*vis);
    }
    vec3 b=cross(n,t);
    float an=clamp(anisotropy,-0.9,0.9);
    float aspect=sqrt(1.0-0.9*abs(an));
    vec2 axis=max(vec2(a/aspect,a*aspect),vec2(0.001));
    if(an<0.0) axis=axis.yx;
    vec2 ht=vec2(dot(h,t),dot(h,b))/axis;
    float q=dot(ht,ht)+nh*nh;
    float d=1.0/max(MR_SURFACE_PI*axis.x*axis.y*q*q,1e-14);
    float g=1.0/(1.0+mr_surface_lambda(v,t,b,nv,axis)+mr_surface_lambda(l,t,b,nl,axis));
    float edge=1.0-clamp(dot(v,h),0.,1.);
    vec3 f0=mix(vec3(0.04),base,clamp(metalness,0.,1.));
    vec3 f=f0+(1.0-f0)*(edge*edge*edge*edge*edge);
    return d*g*f/max(4.0*nl*nv,1e-8);
}
"""


def _dot(a, b):
    return sum(x*y for x,y in zip(a,b))


def _unit(vector):
    norm = max(math.hypot(*vector), 1e-12)
    return tuple(x/norm for x in vector)


def _cross(a, b):
    x,y,z = a
    u,v,w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def _clamp(x, lo=0., hi=1.):
    return max(lo,min(hi,x))


def lobe(mode, albedo, n, v, l, h, tangent, roughness, metalness=0., anisotropy=0.):
    """Analytic continuous reference for finite normalized world-space inputs."""
    if type(mode) is str:
        mode = MODES.get(mode, 0)
    if mode not in (1,2,3,4):
        return [0.,0.,0.]
    n,v,l,h = (_unit(row) for row in (n,v,l,h))
    nl,nv = _clamp(_dot(n,l)),_clamp(_dot(n,v))
    if not nl or not nv:
        return [0.,0.,0.]
    albedo = [_clamp(x) for x in albedo]
    if mode == 4:
        return [rgb*(1+width*(2/3-nl))/math.pi for rgb,width in zip(albedo,(.60,.32,.13))]
    r = _clamp(roughness,.045,1.)
    a = r*r
    projection = _dot(tangent,n)
    tangent = [x-y*projection for x,y in zip(tangent,n)]
    if _dot(tangent,tangent)<1e-12:
        tangent = _cross((0,0,1) if abs(n[2])<.9 else (0,1,0), n)
    t = _unit(tangent)
    if mode == 2:
        th = _clamp(_dot(t,h),-1,1)
        power = max(1,2/a-2)
        k = (power+2)*max(0,1-th*th)**(power/2)/(8*math.pi)
        return [(.06+.35*c)*k for c in albedo]
    nh = _clamp(_dot(n,h))
    if mode == 3:
        inverse = 1/max(a,.04)
        d = (2+inverse)*max(0,1-nh*nh)**(inverse/2)/(2*math.pi)
        k = d / max(4*(nl+nv-nl*nv),1e-6)
        return [(.08+.5*c)*k for c in albedo]
    an = _clamp(anisotropy,-.9,.9)
    aspect = math.sqrt(1-.9*abs(an))
    at,ab = max(a/aspect,.001),max(a*aspect,.001)
    if an < 0:
        at,ab = ab,at
    b = _cross(n,t)
    q = (_dot(h,t)/at)**2 + (_dot(h,b)/ab)**2 + nh**2
    d = 1/max(math.pi*at*ab*q*q,1e-14)
    def lambda_(w, nw):
        q = (at*_dot(w,t))**2 + (ab*_dot(w,b))**2
        return (math.sqrt(1+q/max(nw*nw,1e-12))-1)/2
    g = 1/(1+lambda_(v,nv)+lambda_(l,nl))
    k = d*g/max(4*nl*nv,1e-8)
    metal = _clamp(metalness)
    edge = (1-_clamp(_dot(v,h)))**5
    f0 = [.04*(1-metal)+color*metal for color in albedo]
    return [k*(f+(1-f)*edge) for f in f0]


MATERIAL_LOBES = GLSL
