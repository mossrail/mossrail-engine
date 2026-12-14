"""Coherent global-coordinate integer terrain and substrate channels."""
from hashlib import sha256

def score(seed,x,z,salt):
    return int.from_bytes(sha256(f'{seed}:{x}:{z}:{salt}'.encode('ascii')).digest()[:8],'big')
def noise(seed,x,z,period,salt):
    a,u=divmod(x,period);b,v=divmod(z,period)
    def g(i,j):
        return score(seed,i,j,salt)%2001-1000
    return (g(a,b)*(period-u)*(period-v)+g(a+1,b)*u*(period-v)+
            g(a,b+1)*(period-u)*v+g(a+1,b+1)*u*v)//(period*period)
def on_road(x,z,path):
    for (a,b),(c,d) in zip(path,path[1:]):
        dx,dz=c-a,d-b;ux,uz=x-a,z-b
        length=dx*dx+dz*dz;projection=ux*dx+uz*dz
        if projection<=0 or length==0:
            hit=ux*ux+uz*uz<=1
        elif projection>=length:
            hit=(x-c)**2+(z-d)**2<=1
        else:
            hit=(ux*dz-uz*dx)**2<=length
        if hit:
            return True
    return len(path)==1 and (x-path[0][0])**2+(z-path[0][1])**2<=1
def field(seed,x,z,settings):
    sea,amp=settings['sea_level'],settings['amplitude']
    coarse=noise(seed,x,z,28,'coarse')
    middle=noise(seed,x,z,12,'middle')
    fine=noise(seed,x,z,5,'fine')
    h=sea+(2000+3*coarse+middle+fine)*amp//5000
    river=settings['river_z']+noise(seed,x,0,21,'river')*4//1000
    rd=abs(z-river)
    lake=settings['lake'];ld=(x-lake['x'])**2+(z-lake['z'])**2
    in_lake=ld<=lake['radius']**2 and lake['radius']>0
    if rd<=1 or in_lake:
        h=min(h,sea-(2 if rd==0 or in_lake and 4*ld<=lake['radius']**2 else 1))
    water=sea if h<sea else None
    road=on_road(x,z,settings['road'])
    if water is not None:
        biome,material=('river' if rd<=1 else 'lake' if in_lake else 'sea'),'sediment'
    elif h>=sea+max(2,amp//2):
        biome,material='mountain','rock'
    elif coarse < -240:
        biome,material='valley','grass'
    else:
        biome='forest' if noise(seed,x,z,11,'canopy')>180 else 'plain'
        material='grass'
    if road and water is None:
        material='road'
    void=noise(seed,x,z,9,'cave')
    cave=min(999999,(void+1000)*500)<settings['cave_ppm'] and h>=sea-2
    # Sparse mouths are only cut where an authored rock terrain actually has a cave.
    opening=cave and biome=='mountain' and score(seed,x,z,'mouth')%23==0
    cave_interval=[h-8,h if opening else h-5] if cave else None
    return {'height':h,'biome':biome,'material':material,'water':water,'road':road,
            'cave':cave_interval,'opening':opening,
            'layers':[{'material':'bedrock','min_y':h-16,'max_y':h-9},
                      {'material':'rock','min_y':h-8,'max_y':h-4},
                      {'material':'subsoil','min_y':h-3,'max_y':h-1},
                      {'material':material,'min_y':h,'max_y':h}]}
