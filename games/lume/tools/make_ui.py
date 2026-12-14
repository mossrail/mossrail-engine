"""Data-driven layout. The same file controls native snapshots and the live game."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def item(id,kind,at,size,**kw): return dict(id=id,kind=kind,at=at,size=size,**kw)
def label(id,at,size,value,**kw): return item(id,"text",at,size,color=kw.pop("color","ink"),text=value,**kw)
def title_view(orientation):
    mobile=orientation=="portrait"
    y=106 if mobile else 24
    def ui(id,kind,at,size,**kw):return item(id,kind,at,size,orientation=orientation,**kw)
    return [
        ui("title-paper-"+orientation,"panel",[0,y+33],[218,53],skin="paper",x="center"),
        ui("wordmark-"+orientation,"image",[0,y+13],[104,27],image="wordmark",x="center"),
        ui("title-sub-"+orientation,"text",[0,y+47],[195,12],text="E O VALE DAS LANTERNAS",color="ink",x="center",align="center",scale=2),
        ui("title-call-"+orientation,"text",[0,y+68],[158,10],text="SIGA O FIO DE LUZ",color="leaf",x="center",align="center"),
        ui("scene-hero-"+orientation,"image",[-14,-12] if mobile else [-9,-10],[63,60],image="traveller",x="end",y="end"),
        ui("seal-"+orientation,"image",[0 if mobile else -86,y-63 if mobile else y-12],[57,52],image="seal",x="center")
    ]
def book(orientation):
    wide=orientation=="landscape"
    return [
       item("placa-"+orientation,"panel",[9,7],[131,19],orientation=orientation,skin="paper"),
       item("current-"+orientation,"text",[14,12],[123,9],orientation=orientation,bind="chapter",color="ink"),
       item("hint-"+orientation,"panel",[0,-6],[253 if wide else 216,15 if wide else 59],orientation=orientation,skin="paper",x="center",y="end"),
       item("notice-"+orientation,"text",[0,-9],[241 if wide else 197,10 if wide else 48],orientation=orientation,
            bind="story",color="ink",x="center",y="end",lines=1 if wide else 5),
       item("light-indicator-"+orientation,"panel",[-8,7],[101,19],orientation=orientation,skin="paper",x="end"),
       item("signal-"+orientation,"text",[-13,12],[94,9],orientation=orientation,bind="signal",color="leaf",x="end",align="end")
    ]
def ending(name):
    return [
       item("ending-note","panel",[0,-10],[198,89],skin="paper",x="center",y="center"),
       item("ending-seal","image",[0,-62],[57,52],image="seal",x="center",y="center"),
       label("heading",[0,-43],[180,20],"O VALE ACENDEU",x="center",y="center",align="center",scale=2),
       item("last-story","text",[0,2],[166,43],bind="story",color="ink",x="center",y="center",lines=4)
    ]
skin=dict(version=1,font="assets/letras.font.json",
          colors=dict(ink="#424f3d",leaf="#567749"),skins={"paper":{"file":"assets/paper.png","border":[5,5,5,5]}},
          images={"seal":"assets/brand.png","traveller":"assets/traveller.png","wordmark":"assets/wordmark.png"},
          views={"title":title_view("landscape")+title_view("portrait"),
                 "play":book("landscape")+book("portrait"),
                 "chapter":[item("chapter-sheet","panel",[0,13],[221,58],skin="paper",x="center",y="center"),
                            item("chapter-heading","text",[0,-3],[202,13],bind="subtitle",color="leaf",x="center",y="center"),
                            item("chapter-copy","text",[0,21],[202,36],bind="story",color="ink",x="center",y="center",lines=4)],
                 "ending":ending("ending"),"credits":ending("credits")})
(root/"interface.json").write_text(json.dumps(skin,indent=2,ensure_ascii=False)+"\n")
