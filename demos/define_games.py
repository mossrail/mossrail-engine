"""Versioned fixtures for the bridge, canopy, authored replay and provisional board pilot."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

D = Path(__file__).parent.resolve()
STUDIO = D / "studio"
engine = Path(sys.argv[1]).resolve()
palette = json.loads((STUDIO/"art/vigia.json").read_text())["palette"]


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def asset_ref(name):
    return f"art/{name}.json"


def rig(name,family,assets,bones,parts,clips,anchors=None,boxes=None):
    save(STUDIO/f"{name}.rig.json",dict(version=1,family=family,assets={n:asset_ref(n) for n in assets},bones=bones,
                                      parts=parts,clips=clips,anchors=anchors or {}, boxes=boxes or []))


def bone(name,offset,parent=None):
    return dict(id=name, offset=offset, **({"parent":parent} if parent else {}))


def part(id,asset,at,order=0,offset=(0,0)):
    return dict(id=id,asset=asset,bone=at,order=order,offset=offset)


def chain(prefix,offset,skin):
    top,knee,foot=(f"{prefix}-{s}" for s in ("hip","knee","toe"))
    return [bone(top,offset,"root"),bone(knee,[0,9],top),bone(foot,[0,9],knee)], [
        part(top,"coxa",top,-1),part(knee,"coxa",knee,-1),part(foot,skin,foot,-1)], [top,knee,foot]


def contact(name,joints,target,last,space="world"):
    return dict(id=name,bones=joints,**{"from":0},until=last,target=target,bend=1,space=space)


bl,bp,bc=chain("right",[2,4],"garra")
al,ap,ac=chain("left",[7,4],"garra")
bird_bones=[bone("root",[0,0]),bone("wing",[1,-5],"root")]+bl+al
bird_art=[part("torso","harpia-corpo","root",1),part("wing","harpia-asa","wing",2)]+bp+ap
event=dict(id="harpia-contact",tick=0,type="cue",data="landing",once=True)
brake=dict(ticks=21,bones={"wing":[dict(tick=0,angle=-21,curve="ease"),dict(tick=16,angle=11)]},
           parts={"wing":[dict(tick=0,order=2,frame="aberta"),dict(tick=13,order=2,frame="fechada")]},
           contacts=[contact("garra-direita",bc,[159,125],20),contact("garra-esquerda",ac,[166,125],20)],events=[event])
rest=dict(ticks=45,bones={"wing":[dict(tick=0,angle=11)]},parts={"wing":[dict(tick=0,frame="fechada")]},
          contacts=[contact("garra-direita",bc,[159,125],44),contact("garra-esquerda",ac,[166,125],44)],events=[event])
flight=dict(ticks=40,bones={"wing":[dict(tick=t,angle=a,curve="ease") for t,a in
               [(0,-21),(6,21),(12,-12),(19,17),(28,-6),(39,-21)]]})
rig("harpia","bird",["harpia-corpo","harpia-asa","coxa","garra"],bird_bones,bird_art,
    {"flight":flight,"brake":brake,"rest":rest}, {"landing":dict(bone="right-toe",offset=[0,0])},
    [dict(id="torso",bone="root",rect=[-12,-10,24,15],type="hurt")])

hl,hp,hc=chain("right",[5,1],"bota")
ll,lp,lc=chain("left",[-3,1],"bota")
rig("vigia","biped",["vigia","coxa","bota"],[bone("root",[0,0])]+hl+ll,[part("body","vigia","root",1)]+hp+lp,
    {"guard":dict(ticks=140,contacts=[contact("bota-direita",hc,[4,12],139,"root"),contact("bota-esquerda",lc,[-4,12],139,"root")]),
     "strike":dict(ticks=12,bones={"root":[dict(tick=0,offset=[0,0]),dict(tick=3,offset=[-8,-2],curve="ease"),
                                               dict(tick=11,offset=[0,0])]},
                   contacts=[contact("bota-direita",hc,[259,133],11),contact("bota-esquerda",lc,[251,133],11)])})
ql,qp,qc=chain("front",[10,-5],"garra")
rl,rp,rc=chain("rear",[-9,-5],"garra")
rig("jaguar","quadruped",["jaguar","coxa","garra"],[bone("root",[0,0])]+ql+rl,[part("body","jaguar","root",1)]+qp+rp,
    {"watch":dict(ticks=150,contacts=[contact("front",qc,[10,8],149,"root"),contact("rear",rc,[-9,8],149,"root")],
                  parts={"body":[dict(tick=0,frame="idle"),dict(tick=45,frame="watch"),dict(tick=90,frame="idle")]})})

for name, sfx in {
    "tap":dict(wave="triangle",freq_start=370,freq_end=220,attack=.002,decay=.075,sustain=.2,release=.04,gain=.24),
    "landing":dict(wave="pink",attack=.002,decay=.15,sustain=.12,release=.09,gain=.43),
    "impact":dict(wave="triangle",freq_start=85,freq_end=38,attack=.006,decay=.20,sustain=.10,release=.10,gain=.48),
    "water":dict(wave="pink",attack=.15,decay=.15,sustain=.42,hold=2.9,release=.20,gain=.2),
    "chime":dict(wave="square",freq_start=520,freq_end=780,attack=.006,decay=.15,sustain=.12,release=.09,gain=.21),
}.items():
    save(STUDIO/"sfx"/(name+".json"),sfx)

scores=["t108 o5 l8 e r8 g a c r8 a g e r8 d e g r8 d r8",
        "t108 o4 l4 c r4 a r4 f r4 g r4",
        "t108 o2 l4 c g a e f c g d",
        "t108 l8 C2 r8 r8 C3 C2 r8 C4 r8 C2 r8 r8 C3 C2 r8 C4 r8"]
for i,score in enumerate(scores):
    (STUDIO/"music"/f"channel-{i}.mml").write_text(score+"\n")

def cue(name,bus="sfx",gain=1,cut=None):
    return {"sfx":f"sfx/{name}.json","bus":bus,"gain":gain,**({"filter":{"type":"lowpass","hz":cut}} if cut else {})}


audio=dict(music=dict(tracks=[f"music/channel-{i}.mml" for i in range(4)],scale="C major",loop=True),
           buses=dict(music=.51,ambience=.72,sfx=.86,voice_ui=.80),
           duck=dict(source="sfx",target="music",amount=.64,attack=.004,release=.13),
           cues={"landing":[cue("landing",cut=1600),cue("tap",gain=.5)],
                 "tap":[cue("tap","voice_ui",.52)],"water":[cue("water","ambience",.60,730)],
                 "impact":[cue("impact",cut=400),cue("landing",gain=.6,cut=1800)],
                 "result":[cue("chime","voice_ui")]})
base=dict(version=1,ticks=120,scale=2,capture=96,seed=171,palette=palette,background=20,fog=27,ink=12,audio=audio,font="art/letras.font.json")

def layer(name,at,order=-1,**kw):
    return dict(asset=asset_ref(name),at=at,order=order,**kw)


def person(id,rig,clip,at,**kw):
    return dict(id=id,rig=rig+".rig.json",clip=clip,at=at,contact_shadow=True,shadow_offset=[0,13],**kw)


bridge=dict(base,camera=[dict(tick=0,at=[0,0],curve="ease",marker="begin"),dict(tick=36,at=[16,0],marker="contact"),
                         dict(tick=118,at=[22,0],marker="settled")],
    layers=[layer("serras",[0,25],repeat_x=True,scroll=[.32,0],fog=.19),
            layer("arvore",[306,117],-1),layer("ponte",[97,123],0),layer("ponte",[225,123],0),
            layer("ilha",[74,140],0),layer("ilha",[300,146],0),layer("dossel",[77,22],3,sway=2),layer("dossel",[328,18],3,sway=1)],
    water=[dict(area=[0,120,352,60],source=[8,130],flow=[.93,.24],color=21,foam=30,rate=2,reflection=True,
                obstacles=[[87,137,26,13],[271,134,24,19]],
                currents=[{"area":[37,125,42,28],"flow":[1.16,.07]},{"area":[111,142,88,28],"flow":[.76,.32]}])],
    actors=[person("harpia","harpia","flight",[89,58],keys=[
          dict(tick=0,at=[89,58],curve="ease"),dict(tick=39,at=[156,110]),dict(tick=58,at=[157,110]),
          dict(tick=90,paused=True),dict(tick=104,paused=False)],behavior=dict(initial="fly",blackboard={"landing":False},
          states={"locomotion":{"clip":"flight"},"fly":{"parent":"locomotion","transitions":[{"id":"begin-brake","to":"brake",
             "priority":10,"if":[{"var":"landing","value":True}]}]},
             "brake":{"clip":"brake","transitions":[{"id":"hold","to":"rest","after":20,"priority":1}]},
             "rest":{"clip":"rest"}}),inputs=[dict(tick=39,values={"landing":True})]),
            person("vigia","vigia","guard",[284,113]),person("onca","jaguar","watch",[74,130])],
    effects=[dict(tick=0,cue="water"),dict(tick=40,actor="harpia",anchor="landing",marker="spray")],
    dialogue=[dict(tick=80,until=120,text="Ponte das Raízes · Coração da Mata",reveal=1)])
save(STUDIO/"ponte.scene.json",bridge)

canopy=dict(base,ticks=96,background=27,
    layers=[layer("serras",[0,45],repeat_x=True,scroll=[.35,0],fog=.4),
            layer("arvore",[166,140],0),layer("arvore",[27,150],-1,fog=.4),layer("arvore",[305,146],-1,fog=.4),
            layer("dossel",[102,21],2,sway=2),layer("dossel",[296,26],2,sway=1),layer("arco-horizontal",[111,58],2)],
    effects=[dict(tick=0,cue="water"),dict(tick=65,at=[161,112],marker="semente")],
    camera=[dict(tick=0,at=[0,0],curve="ease"),dict(tick=80,at=[8,0],marker="canopy")],
    dialogue=[dict(tick=20,until=96,text="Trinca de Barro · Coração da Mata")])
save(STUDIO/"coracao.scene.json",canopy)

moves=[]
tie=[0,1,2,4,3,5,7,6,8]
for cells in [tie,tie,[0,3,1,4,2],[3,0,4,1,8,2],[3,0,4,1,8,2]]:
    for cell in cells:
        entry=dict(tick=4+len(moves)*8,cell=cell)
        if len(moves)==22:
            entry["use_token"]=True
        moves.append(entry)
board=dict(base,ticks=304,background=27,ink=11,
    board=dict(moves=moves,background=13,accent=22,flash_ticks=24),
    event_cues={"move":"tap","impact":"impact","result":"result"},
    layers=[layer("serras",[0,58],repeat_x=True,scroll=[0,0],fog=.5),layer("arvore",[251,146],-1,fog=.11),
            layer("arco-compacto",[257,23],3),layer("ilha",[248,144],0)],
    prefabs={"guardiao":{"rig":"vigia.rig.json","clip":"guard","behavior":{
        "initial":"neutral","blackboard":{"hit":False},"states":{
            "neutral":{"clip":"guard","transitions":[{"id":"impacto","to":"strike","priority":2,
                 "if":[{"var":"hit","value":True}],"set":{"hit":False}}]},
            "strike":{"clip":"strike","transitions":[{"id":"retorno","to":"neutral","after":12}]}}},
        "event_inputs":{"impact":{"hit":True}}}},
    actors=[dict(id="guardiao",prefab="guardiao",at=[255,121]),
            dict(id="consorcio",rig="jaguar.rig.json",clip="watch",at=[219,130],keys=[dict(tick=0,visible=False),
                dict(tick=176,visible=True)])],
    dialogue=[dict(tick=0,until=55,text="Trinca de Barro · Piloto provisório"),
              dict(tick=140,until=180,text="Dois empates. Ficha conquistada."),
              dict(tick=276,until=304,text="Resultado da arena")])
save(STUDIO/"trinca-piloto.scene.json",board)

for name,template in [("farol","platformer"),("posto","topdown-rpg")]:
    game=STUDIO/(name+"-game")
    if not game.exists():
        subprocess.run([engine,"--new",game,"--template",template],check=True)
    (game/"art").mkdir(exist_ok=True)
    for ref in ("vigia","azulejos"):
        shutil.copyfile(STUDIO/"art"/(ref+".json"),game/"art"/(ref+".json"))
    project=json.loads((game/"project.json").read_text())
    asset=json.loads((game/"art/vigia.json").read_text());asset["frames"][0]["hitbox"]=[-4,-7,8,7]
    save(game/"art/vigia.json",asset)
    project["sprites"]["wanderer"]="art/vigia.json"
    project["art_profile"]=dict(reference_height=24,outline="escuro nos pontos de contato",shapes="silhuetas triangulares",
                                light_dir=[-1,-1],detail_density=.38,ramps={"stone":[13,14,15,16,19],"leaf":[20,21,22,24,26]})
    # Keep the collision map and tune the independently authored visual material.
    if name=="farol":
        project["materials"][0].update(atlas="art/azulejos.json",ramp="leaf",
              variants={"default":[{"frame":"base","weight":3},{"frame":"edge","weight":1}]},
              transitions=[{"target":0,"offset":[0,-1],"frame":"grass"}])
        project["tile_overrides"]=[{"at":[3,9],"frame":"edge"}]
    else:
        project["actors"][0]["dialogue"]="PORTÃO ABERTO. SIGA O FACHO."
        project["materials"][0]["ramp"]="stone"
        script=json.loads((game/"input.json").read_text())
        script["events"]=[e for e in script["events"] if e["frame"]!=88]
        save(game/"input.json",script)
    save(game/"project.json",project)
    replay=dict(version=1,ticks=120 if name=="farol" else 192,scale=2,capture=70,
                replay={"project":game.name,"input":game.name+"/input.json"})
    save(STUDIO/f"{name}.scene.json",replay)

# Evidence runner renders each referenced source next to this EDL.
cuts=[dict(id="ficha",source="trinca",**{"in":112,"out":187},wide=[0,0,320,180],vertical=[16,37,120,103],vertical_fit=True,
           title="TRINCA EM 3X3",caption="Dois empates dão uma ficha.",hook="Tabuleiro e ficha visíveis no primeiro plano."),
      dict(id="impacto",source="trinca",**{"in":176,"out":274},wide=[0,0,320,180],vertical=[169,41,123,100],vertical_fit=True,
           transition="dissolve",fade_ticks=4,caption="A trinca causa dano na arena.",hook="Golpe e queda da barra de vida."),
      dict(id="travessia",source="farol",**{"in":24,"out":101},wide=[0,0,320,180],vertical=[68,11,90,160],
           title="FAROL DAS BRUMAS",caption="Salte e atravesse o vão.",hook="Salto demonstrado pelo replay."),
      dict(id="marca",source="coracao",**{"in":23,"out":95},wide=[0,0,320,180],vertical=[98,35,130,100],vertical_fit=True,
           transition="dissolve",fade_ticks=6,caption="Arco · Pixel Engine",hook="Assinatura em pixel art.",
           audio=[{"tick":39,"gain":1,"curve":"ease"},{"tick":71,"gain":0}])]
save(STUDIO/"arco.edl.json",dict(version=1,title="Arco",story="Ficha após dois empates, trinca, impacto na arena, salto e marca final.",shots=cuts))
