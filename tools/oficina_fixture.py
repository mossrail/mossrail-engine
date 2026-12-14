"""Build tiny editable native-scale workshop regression scenes."""
from pathlib import Path
import json

def put(folder,name,data):
    (folder/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")

def build(folder):
    folder.mkdir(parents=True,exist_ok=True)
    dirs=("s","sw","w","nw","n","ne","e","se")
    takes={}
    art=dict(version=1,id="nilo",size=[15,18],palette=["#222535","#C48152","#F4C078","#FDE3A0","#2A7473","#7FB596","#1F2A2B","#42568B"],layers=[dict(id="ink")],cels={},frames=[])
    for i,d in enumerate(dirs):
        sign=0 if d in ("s","n") else -1 if "w" in d else 1
        for gait in range(3):
            rows=[list("."*15) for _ in range(18)]
            def ink(x,y,w,h,c):
                for yy in range(y,y+h):
                    for xx in range(x,x+w):
                        rows[yy][xx]=str(c)
            left=14+[0,-1,1][gait]; right=14+[0,1,-1][gait]
            ink(4,left,3,3,0); ink(8,right,3,3,0)
            ink(5,left,1,2,7); ink(9,right,1,2,7)
            ink(4,8,7,7,0); ink(5,9,5,5,4); ink(5+sign,10,3,2,5)
            ink(3+sign,2,9,7,0); ink(4+sign,3,7,5,1)
            ink(4+sign,1,2,4,0); ink(9+sign,1,2,4,0)
            ink(5+sign,2,1,2,2); ink(9+sign,2,1,2,2)
            if "n" in d:
                ink(4+sign,3,7,5,1); ink(5+sign,3,4,2,2); ink(6-sign,10,3,3,7)
                if sign: ink(7+3*sign,5,1,1,0)
            else:
                ink(5+sign,6,5,2,3)
                if sign<=0: ink(5+sign,5,1,1,0)
                if sign>=0: ink(9+sign,5,1,1,0)
                ink(7+sign,6,1,1,6)
            id=f"{d}-{gait}"
            art["cels"][id]=["".join(row) for row in rows]
            art["frames"].append(dict(id=id,duration=4,pivot=[7,16],cels={"ink":id},anchors={"left_foot":[5,left+2],"right_foot":[9,right+2],"face":[7+sign,5]}))
        takes[d]=[f"{d}-{i}" for i in range(3)]
    put(folder,"nilo.json",art)
    bank=dict(version=1,id="shore-ink",size=[18,20],palette=["#77AFA1","#BBD0A0","#DEBA78","#456E64"],layers=[dict(id="ink")],frames=[dict(id="bank",duration=1,pivot=[0,0],cels={"ink":"bank"})],cels={"bank":["."*18 for _ in range(20)]})
    for y in range(20):
        x=9+(y//4)%2
        row=list(bank["cels"]["bank"][y]); row[x-3:x+1]=list("3220")
        if y%3==0: row[x+1:x+5]=list("1110")
        bank["cels"]["bank"][y]="".join(row)
    put(folder,"shore.json",bank)
    def shape(id,kind,r,c,z=0): return dict(id=id,kind=kind,rect=r,color=c,level=z)
    def world(id,at,volumes,links=(),decals=(),interactions=()):
        put(folder,f"{id}.json",dict(version=1,id=id,size=[160,96],volumes=volumes,
            links=links,decals=decals,interactions=interactions,player=dict(at=at,level=0,asset="nilo.json",body=[-3,-2,7,3],takes=takes)))
    field=shape("grass","floor",[0,0,160,96],"#638569")
    path=[]
    for i,(x,y,w,h,c) in enumerate([(1,41,45,11,"#B7A57B"),(116,41,44,11,"#B7A57B"),(4,6,35,5,"#789B70"),(117,79,31,5,"#789B70"),(6,81,26,5,"#487B70"),(139,15,14,5,"#487B70"),(38,29,9,15,"#496A58"),(126,53,7,8,"#43594B")]):
        path.append(shape(f"path{i}","decor",[x,y,w,h],c))
    for i,y in enumerate([9,17,26,31,59,68,78,90]):
        x=59+i*3%27
        path.append(shape(f"flow{i}","decor",[x,y,12+(i*3)%10,1],"#428F9C"))
    deck=[shape("deck","floor",[41,35,85,20],"#C99E67",1),
          shape("bridge-rear","decor",[42,35,83,3],"#8A6454",1),
          shape("bridge-shadow","decor",[42,54,83,3],"#664D48",1),
          shape("bridge-front","occluder",[41,52,85,3],"#775345",1)]
    for i,x in enumerate(range(46,123,6)):
        deck.append(shape(f"plank{i}","decor",[x,38,1,14],"#9E745A",1))
    links=[dict(id="up-west",rect=[46,38,1,13],**{"from":0,"to":1}),
           dict(id="down-west",rect=[45,38,1,13],**{"from":1,"to":0}),
           dict(id="down-east",rect=[121,38,1,13],**{"from":1,"to":0}),
           dict(id="up-east",rect=[120,38,1,13],**{"from":0,"to":1})]
    world("bridge",[24,46],[field,shape("river","water",[52,0,64,96],"#326D7B"),*path,*deck],links,
          [dict(id="painted-bank",asset="shore.json",frame="bank",at=[42,62],level=0)])
    world("shelter",[76,64],[field,shape("track","decor",[72,53,16,40],"#B7A57B"),
        shape("wood-floor","floor",[48,15,68,39],"#C89E72"),
        shape("wall-left","solid",[48,23,5,31],"#684E44"),
        shape("wall-right","solid",[111,23,5,31],"#684E44"),
        shape("front-left","solid",[48,49,22,5],"#775549"),
        shape("front-right","solid",[86,49,30,5],"#775549"),
        shape("back","solid",[48,15,68,6],"#684E44"),
        shape("table","solid",[92,26,13,9],"#865D4C"),
        shape("roof","occluder",[45,14,74,20],"#514B66"),
        shape("eave","occluder",[45,34,74,3],"#7A6377")],interactions=[dict(id="lantern",event="lantern_checked",at=[90,27],level=0,reach=6)])
    put(folder,"bridge.replay.json",dict(capture_every=12,steps=[dict(move="e",ticks=104),dict(move="w",ticks=104)],
        **{"assert":[dict(tick=21,equals=dict(at=[46,46],level=1,link="up-west")),dict(tick=71,equals=dict(level=1)),
            dict(tick=96,equals=dict(at=[121,46],level=0,link="down-east")),dict(tick=207,equals=dict(at=[24,46],level=0))]}))
    put(folder,"shelter.replay.json",dict(capture_every=6,steps=[dict(move="n",ticks=37),dict(move="e",ticks=25),dict(move="interact",ticks=1),dict(move="s",ticks=38)],
        **{"assert":[dict(tick=36,equals=dict(at=[76,27],occlusion_candidates=["roof"])),
                    dict(tick=61,equals=dict(at=[88,27],hit="table")),dict(tick=62,equals=dict(interaction=dict(id="lantern",target=[90,27],distance=2,event="lantern_checked")))]}))

if __name__=="__main__": build(Path(__file__).resolve().parents[1]/"fixtures"/"oficina")

