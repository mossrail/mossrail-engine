"""Fixed-point weather and coordinate-stable vegetation instance transforms."""
from hashlib import sha256
from math import isqrt

PPM=1_000_000
SEASONS=('spring','summer','autumn','winter')
WEATHER={'clear':(0,0,40,70,140),'rain':(1000,0,480,750,360),
         'snow':(0,1000,540,690,260),'storm':(1000,0,650,990,960)}
BIOMES={'plain','valley','grass','grassland','forest'}

def pick(*keys):
    return int.from_bytes(sha256(':'.join(map(str,keys)).encode('ascii')).digest()[:8],'big')

def mix(a,b,t): return (a*(PPM-t)+b*t)//PPM

def environment(seed,tick,day_ticks,season_ticks,weather):
    left=(0,'clear',0); right=None
    for row in weather:
        point=row['tick'],row['kind'],row['intensity']
        if point[0]>tick:
            right=point
            break
        left=point
    if right is None: right=left
    change=(tick-left[0])*PPM//(right[0]-left[0]) if right[0]>left[0] else 0
    def climate(row):
        _,kind,intensity=row
        r,s,f,c,w=WEATHER[kind]
        return r*intensity,s*intensity,12_000+f*intensity,36_000+c*intensity,90+w*intensity//1000
    rain,snow,fog,cloud,wind_speed=(mix(a,b,change) for a,b in zip(climate(left),climate(right)))
    season=(tick//season_ticks)%4; season_ppm=tick%season_ticks*PPM//season_ticks
    phase=tick%day_ticks*PPM//day_ticks
    seasonal=mix((750,920,720,500)[season],(750,920,720,500)[(season+1)%4],season_ppm)
    span=seasonal*440
    distance=abs(phase-500_000)
    sun=max(0,PPM-distance*distance*PPM//(span*span))
    sun=sun*(PPM-min(PPM,cloud)*3//4)//PPM
    sky=[mix(a,b,sun) for a,b in zip((15,24,47),(139,190,243))]
    slot,partial=divmod(tick*8,day_ticks)
    def gust(s,a): return (pick('wind',seed,s,a)%2001)-1000
    wind=[mix(gust(slot,a),gust(slot+1,a),partial*PPM//day_ticks)*wind_speed//1000 for a in range(2)]
    return {'tick':tick,'season':SEASONS[season],'season_ppm':season_ppm,'day_ppm':phase,
            'weather':left[1],'next_weather':right[1],'transition_ppm':change,'sun_ppm':sun,
            'sky_rgb':sky,'wind':wind,'precipitation_ppm':rain+snow,'rain_ppm':rain,'snow_ppm':snow,
            'fog_ppm':min(PPM,fog),'cloud_ppm':min(PPM,cloud),'water_level_offset':min(8,rain//125_000),
            'water_flow':[v*(100+rain//10000)//1000 for v in wind]}

def placement(seed,rx,rz,cells,sample):
    candidates=[]
    for z in range(rz*cells,(rz+1)*cells):
        for x in range(rx*cells,(rx+1)*cells):
            cell=sample(x,z)
            if (cell['biome'] in BIOMES and cell['material']=='grass' and not cell['road']
                and cell['water'] is None and not cell['opening']):
                candidates.append((pick('vegetation',seed,x,z),x,z,cell))
    return sorted(candidates)[:16]

def instances(candidates,env,interaction=None):
    out=[]
    for score,x,z,cell in candidates:
        influence=0
        if interaction is not None:
            px,pz=interaction['pos']; radius=interaction['radius']
            distance=isqrt((x-px)**2+(z-pz)**2)
            influence=max(0,radius-distance)*interaction['strength']*1000//radius
        yaw=score%360_000
        phase=(yaw+45_000)//90_000%4
        wx,wz=env['wind']; signed=(wx,wz,-wx,-wz)[phase]
        bend=max(-20_000,min(20_000,signed*15+influence//150))
        kind='tree' if cell['biome']=='forest' or cell['biome']=='valley' and score%4==0 else 'grass'
        out.append({'id':f'veg:{x}:{z}','kind':kind,'at':[x,cell['height'],z],
                    'yaw_mdeg':yaw,'bend_mdeg':bend,'interaction_ppm':influence})
    return out
