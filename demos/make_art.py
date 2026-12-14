"""Geometry and hand-placed pixels for original, unapproved demonstration art."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).parent / "studio"
PAL = """101222 191936 252345 37325C 55416C 765078 9C5E83 C07083
E68979 FBA46F FFD086 FFE8B0 FFF5D9 25233A 39344C 53435B 715361
91646D B88079 D69C83 18334B 225268 2B7280 378D82 5EAA85 92C785
C3DF9B 2B3153 405482 5C76AC 88A3D2 F26091""".split()
COLORS = ["#" + code for code in PAL]
SYMBOLS = "0123456789ABCDEFGHIJKLMNOPQRSTUV"


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def pixels(w, h, draw):
    image = Image.new("L", (w, h), 255)
    pen = ImageDraw.Draw(image)
    draw(pen)
    return ["".join("." if c == 255 else SYMBOLS[c] for c in image.crop((0, y, w, y + 1)).getdata()) for y in range(h)]


def asset(id, size, pivot, variants, *, kind="sprite", safe=None):
    doc = dict(version=1, id=id, kind=kind, palette=COLORS, size=size, layers=[dict(id="art")], cels={}, frames=[],
               provenance=dict(source="Amostra original criada para a Pixel Engine", approval="fixture"))
    for i, (name, fn) in enumerate(variants.items()):
        cel = f"ink-{i}"
        doc["cels"][cel] = pixels(*size, fn)
        doc["frames"].append(dict(id=name, pivot=pivot, duration=8, hitbox=[-3, -6, 6, 6], cels=dict(art=cel)))
    if safe:
        doc["safe_region"] = safe
    save(ROOT / "art" / f"{id}.json", doc)
    return doc


def cat(pen, ear=0):
    pen.polygon([(3, 13), (11, 9), (28, 9), (34, 7), (38, 12), (38, 18), (32, 20),
                 (32, 25), (27, 25), (26, 19), (16, 19), (14, 25), (8, 25), (9, 18),
                 (3, 21), (1, 20), (1, 14)], fill=13)
    pen.polygon([(4, 13), (13, 10), (28, 10), (34, 9), (37, 12), (37, 17), (31, 19),
                 (30, 24), (28, 24), (27, 18), (15, 18), (13, 24), (10, 24), (11, 17),
                 (3, 20), (2, 18)], fill=9)
    pen.polygon([(13, 15), (21, 16), (29, 14), (35, 15), (35, 17),
                 (29, 19), (17, 18), (11, 19)], fill=10)
    pen.polygon([(31, 9), (32, 6-ear), (35, 7), (36, 11)], fill=9)
    pen.polygon([(29, 11), (29, 7+ear), (32, 8), (33, 12)], fill=8)
    pen.point([(35, 12), (36, 12)], fill=13)
    pen.point([(35, 11), (7, 13), (9, 12), (34, 17), (35, 16)], fill=12)
    pen.point([(15,12),(18,14),(20,12),(23,14),(25,11),(27,13),(13,15),(21,16),(29,15),(11,19),(29,20),(4,16)], fill=17)


jaguar = asset("jaguar", (40, 28), (20, 24), {"idle": cat, "watch": lambda p: cat(p, 1)})
jaguar["layers"].append(dict(id="glint", group="finish"))
jaguar["groups"] = [dict(id="finish")]
jaguar["frames"][0]["anchors"] = {"eye": [35, 12], "front_paw": [29, 24]}
save(ROOT / "art" / "jaguar.json", jaguar)

def moon(p, c=10):
    p.ellipse((3, 3, 20, 20), fill=27)
    p.ellipse((5, 4, 19, 18), fill=c)
    p.ellipse((11, 2, 22, 15), fill=255)
    p.line([(14, 7),(18, 7)], fill=12)
    p.line([(16, 5),(16, 9)], fill=12)
    p.point([(6, 15),(8, 17),(4, 11),(16, 17)], fill=11)


def diamond(p, c=24):
    p.polygon([(12, 2),(20, 10),(12, 21),(4, 10)], fill=27)
    p.polygon([(12, 4),(17, 10),(12, 18),(7, 10)], fill=c)
    p.polygon([(12, 5),(15, 10),(12, 13),(9, 10)], fill=26)


def ember(p, c=8):
    p.polygon([(12, 3),(15, 9),(17, 7),(19, 14),(15, 20),(9, 20),(5, 14),(7, 10),(8, 13)], fill=13)
    p.polygon([(12, 6),(15, 13),(17, 10),(17, 16),(14, 18),(10, 18),(7, 15)], fill=c)
    p.polygon([(12, 12),(15, 16),(12, 18),(10, 16)], fill=10)


for name, pen, tints in [("lua-impossivel",moon,(10,11,28)), ("broto",diamond,(24,25,21)), ("brasa",ember,(8,9,17))]:
    doc=asset(name,(24,24),(12,12),{state: (lambda p, tint=tint: pen(p,tint))
                for state,tint in zip(("idle","selected","disabled"),tints)},kind="icon",safe=[2,2,20,20])
    for f in doc["frames"]:
        f["state"]=f["id"]
    doc["reduced_motion"]="idle"
    save(ROOT/"art"/f"{name}.json",doc)


def crest(p, compact=False):
    x=20 if compact else 13
    p.polygon([(x, 2),(x+10,10),(x+8,20),(x,26),(x-8,20),(x-10,10)],fill=13)
    p.polygon([(x,4),(x+8,11),(x+6,19),(x,24),(x-6,19),(x-8,11)],fill=23)
    p.polygon([(x,6),(x+5,14),(x,19),(x-5,14)],fill=25)
    p.polygon([(x,8),(x+1,13),(x+5,13),(x+1,15),(x,19),(x-1,15),(x-5,13),(x-1,13)],fill=12)
    if compact:
        p.line([(x-10,29),(x+10,29)],fill=17)
        return
    x=31
    # Custom shapes for ARCO. The counters are transparent cutouts.
    for curves in (
        [[(0,19),(4,8),(7,8),(11,19)],[(3,15),(8,15)]],
        [[(0,19),(0,8),(7,8),(10,11),(7,14),(1,14)],[(5,14),(11,19)]],
        [[(11,9),(5,8),(1,12),(1,17),(5,19),(11,18)]],
        [[(4,8),(8,8),(11,12),(11,16),(8,19),(4,19),(1,16),(1,12),(4,8)]],
    ):
        for curve in curves:
            p.line([(x+a,b+1) for a,b in curve],fill=17,width=3)
            p.line([(x+a,b) for a,b in curve],fill=11,width=2)
        x+=15
    p.line([(31,23),(87,23)],fill=23)
    p.point([(30,24),(88,24),(59,25)],fill=25)


for compact,name in [(False,"arco-horizontal"),(True,"arco-compacto")]:
    doc=asset(name,(96,32) if not compact else (40,32),(1,1),{"marca":lambda p:crest(p,compact)},kind="logo")
    doc["frames"][0]["variant"]="compact" if compact else "horizontal"
    save(ROOT/"art"/f"{name}.json",doc)


def harpy(p):
    p.polygon([(2,14),(8,9),(16,8),(20,4),(25,4),(27,8),(31,9),(26,12),(26,18),(20,24),
               (13,23),(9,19),(3,22)],fill=13)
    p.polygon([(3,15),(10,10),(19,9),(22,5),(25,5),(26,9),(29,9),(25,11),(25,17),(19,23),
               (13,22),(9,18),(3,21)],fill=17)
    p.polygon([(22,6),(24,5),(26,8),(25,12),(22,16),(18,16),(19,11)],fill=11)
    p.polygon([(11,14),(16,11),(21,12),(20,19),(18,22),(13,20)],fill=15)
    p.polygon([(25,8),(31,9),(27,11),(25,10)],fill=9)
    p.point([(24,8),(17,17),(19,18),(5,17)],fill=12)
    p.point((25,8),fill=13)


def wing(p, fold=False):
    if fold:
        p.polygon([(12,6),(24,9),(29,15),(21,15),(17,13),(7,13),(2,17),(0,15),(2,9)],fill=13)
        p.polygon([(12,7),(23,10),(27,14),(21,13),(16,12),(7,12),(2,16),(1,14),(4,9)],fill=3)
        p.line([(2,12),(11,8),(21,10),(24,12)],fill=17)
    else:
        p.polygon([(0,12),(9,4),(22,2),(38,5),(36,12),(30,15),
                   (25,15),(23,19),(18,18),(13,22),(10,20),(7,23),(3,21)],fill=13)
        p.polygon([(1,12),(10,5),(22,3),(37,6),(35,11),(30,13),(25,13),(22,17),
                   (17,16),(12,20),(10,18),(6,21),(3,20)],fill=28)
        p.line([(4,11),(13,6),(25,5),(33,7)],fill=29,width=2)
        for x in (10,15,21,27,33):
            p.line([(x,7),(x-4,16)],fill=3)
        p.line([(4,14),(10,10),(19,9)],fill=17)


asset("harpia-corpo",(33,26),(16,17),{"torso":harpy})
asset("harpia-asa",(40,24),(6,11),{"aberta":wing,"fechada":lambda p:wing(p,True)})


def limb(p, shade):
    p.polygon([(2,0),(5,0),(6,3),(4,9),(2,9),(1,7)],fill=13)
    p.line([(3,1),(3,5),(2,7)],fill=shade,width=2)


def paw(p, shade):
    p.polygon([(3,0),(6,0),(7,3),(9,5),(9,7),(5,7),(4,5),(2,7),(0,7),(2,3)],fill=13)
    p.line([(5,1),(5,4),(8,6)],fill=shade,width=2)
    p.point([(2,6),(8,6)],fill=11)


asset("coxa",(8,10),(3,1),{"idle":lambda p:limb(p,9)})
asset("garra",(10,8),(4,5),{"idle":lambda p:paw(p,9)})
asset("bota",(10,8),(4,5),{"idle":lambda p:paw(p,23)})


def explorer(p):
    p.polygon([(7,1),(13,1),(16,5),(14,11),(16,16),(15,24),(5,24),(3,16),(5,10),(4,5)],fill=13)
    p.polygon([(6,5),(9,2),(13,2),(15,6),(13,9),(7,9)],fill=24)
    p.line([(5,6),(15,6)],fill=26,width=2)
    p.rectangle((8,8,13,12),fill=19)
    p.point((12,9),fill=13)
    p.polygon([(6,12),(12,12),(14,16),(13,21),(6,21),(4,17)],fill=22)
    p.line([(7,13),(9,16),(12,17)],fill=25,width=2)
    p.rectangle((7,20,13,23),fill=16)
    p.point([(6,15),(13,19),(10,21)],fill=12)


explorer=asset("vigia",(19,26),(9,23),{"idle":explorer})
for f in explorer["frames"]:
    f["hitbox"]=[-4,-10,8,10]
save(ROOT/"art"/"vigia.json",explorer)


def tile(p, trim=False, end=False):
    p.rectangle((0,0,15,15),fill=15)
    p.rectangle((0,0,15,2),fill=25 if trim else 16)
    p.line([(0,3),(15,3)],fill=23 if trim else 14)
    p.line([(1,9),(8,9),(8,13),(15,13)],fill=13)
    p.line([(10,4),(14,4),(14,8)],fill=17)
    if end:
        p.line([(0,0),(0,15)],fill=19,width=2)
    p.point([(2,12),(5,7),(12,10),(6,14)],fill=16)


asset("azulejos",(16,16),(0,0),{"base":tile,"grass":lambda p:tile(p,True),"edge":lambda p:tile(p,True,True)})


def ridges(p):
    p.polygon([(0,43),(15,37),(31,38),(48,23),(63,28),(79,13),(95,34),(111,42),(127,43),(127,69),(0,69)],fill=27)
    p.polygon([(0,49),(23,48),(54,43),(60,35),(80,27),(94,41),(110,47),(127,49),(127,69),(0,69)],fill=20)
    p.line([(3,49),(29,46),(48,42),(60,35),(80,27),(95,42),(116,49)], fill=28)
    p.polygon([(17,48),(45,46),(60,45),(84,49),(100,45),(116,51),(127,50),(127,69),(0,69)],fill=21)


def canopy(p):
    p.polygon([(43,78),(48,49),(47,41),(36,31),(24,33),(20,27),(7,28),(2,20),(8,11),(18,10),(33,5),
               (48,10),(54,2),(73,1),(96,4),(109,10),(114,21),(102,29),(79,27),(64,40),(63,58),(72,78)],fill=20)
    p.polygon([(48,74),(51,43),(44,32),(27,27),(33,24),(54,34),(66,26),(79,24),(62,40),(60,56),(65,76)],fill=16)
    p.polygon([(8,19),(18,12),(38,11),(54,16),(70,10),(90,10),(105,16),(106,23),(89,22),(76,24),(60,21),
               (48,25),(33,19),(19,23)],fill=22)
    p.line([(12,17),(23,13),(37,13),(48,17)],fill=24,width=2)
    p.line([(72,12),(86,12),(96,14)],fill=23,width=2)
    p.line([(56,41),(55,61),(53,74)],fill=19,width=2)
    p.point([(15,15),(26,17),(68,14),(95,16),(36,13),(46,19)],fill=25)


def leaves(p):
    p.line([(57,0),(53,18),(42,29),(29,33),(17,40)],fill=20,width=3)
    for a,b in [(51,10),(48,16),(37,23),(44,23),(23,31),(29,29),(15,36),(47,8),(37,32)]:
        p.polygon([(a-7,b),(a-3,b-4),(a+5,b-2),(a+7,b+1),(a+2,b+3),(a-4,b+2)],fill=23)
        p.line([(a-4,b),(a+2,b-2)],fill=24)


def bridge(p):
    p.polygon([(0,63),(12,50),(23,38),(41,32),(63,31),(85,30),(103,34),(120,47),(127,59),
               (127,67),(113,53),(102,45),(86,43),(66,43),(40,46),(23,52),(9,69),(0,73)],fill=13)
    p.polygon([(0,64),(17,48),(25,39),(42,35),(67,34),(88,33),(103,38),(119,49),(126,59),
               (123,62),(112,50),(98,43),(84,39),(66,39),(44,42),(23,48),(14,56),(0,69)],fill=16)
    p.line([(0,63),(22,44),(39,39),(63,37),(86,36),(105,41),(121,54)],fill=19,width=2)
    p.line([(2,48),(21,33),(42,25),(64,23),(83,23),(106,29),(125,43)],fill=23,width=2)
    for x, y in [(16,37),(36,27),(57,24),(81,23),(103,27),(118,38)]:
        p.line([(x,y-2),(x+1,y+12)],fill=17,width=2)


asset("serras",(128,70),(0,0),{"idle":ridges})
asset("arvore",(116,80),(54,78),{"idle":canopy})
asset("dossel",(62,44),(56,6),{"idle":leaves})
asset("ponte",(128,74),(0,38),{"idle":bridge})

# Authorized fixture for the import workflow is generated from this project-owned art.
atlas=Image.new("RGBA",(80,28))
for i,name in enumerate(("ink-0","ink-1")):
    for y,row in enumerate(jaguar["cels"][name]):
        for x,point in enumerate(row):
            if point!=".":
                ink=PAL[SYMBOLS.index(point)]
                atlas.putpixel((x+i*40,y), tuple(bytes.fromhex(ink))+(255,))
atlas.save(ROOT/"art"/"onca-amostra.png")
save(ROOT/"art"/"onca-import.json",dict(version=1,id="onca-importada",palette=COLORS,frames=[
    dict(id=name,rect=[40*i,0,40,28],pivot=[20,24],duration=8,hitbox=[-3,-6,6,6],anchors={"eye":[35,12]})
    for i,name in enumerate(("idle","watch"))],provenance={"source":"onca-amostra.png, amostra desta entrega"}))

def islet(p):
    p.polygon([(0,20),(9,13),(22,14),(30,8),(42,9),(49,4),(63,4),(70,9),(81,13),(88,22),(87,32),
               (1,32)],fill=13)
    p.polygon([(0,21),(12,16),(25,17),(33,11),(43,12),(49,7),(62,7),(70,12),(82,16),(86,23),
               (85,30),(2,31)],fill=21)
    p.polygon([(8,21),(14,17),(28,18),(37,13),(50,11),(61,9),(69,13),(76,16),(74,20),(57,20),
               (47,18),(36,21),(22,23)],fill=23)
    p.line([(19,18),(32,16),(43,12),(55,11),(61,10)],fill=24)
    p.line([(7,29),(25,25),(32,26),(47,23),(58,24),(63,21)],fill=20)
    p.point([(7,26),(23,20),(55,15),(64,12),(74,18)],fill=25)


asset("ilha",(89,33),(48,15),{"idle":islet})

# The demo font is a monochrome alpha atlas with dedicated Portuguese accents.
caps = {
    "A":0o25755,"B":0o65656,"C":0o34443,"D":0o65556,"E":0o74647,"F":0o74644,"G":0o34553,
    "H":0o55755,"I":0o72227,"J":0o11156,"K":0o55655,"L":0o44447,"M":0o57755,"N":0o57775,
    "O":0o25552,"P":0o65644,"Q":0o25573,"R":0o65655,"S":0o34216,"T":0o72222,"U":0o55557,
    "V":0o55552,"W":0o55775,"X":0o55255,"Y":0o55222,"Z":0o71247,"?":0o61202,".":0o00002,
    " ":0,",":0o00024,":":0o02020,"0":0o25552,"1":0o26227,"2":0o61247,"3":0o61616,
}
marks = {"À":("A","grave"),"Á":("A","acute"),"Â":("A","circ"),"Ã":("A","tilde"),
         "É":("E","acute"),"Ê":("E","circ"),"Í":("I","acute"),"Ó":("O","acute"),
         "Ô":("O","circ"),"Õ":("O","tilde"),"Ú":("U","acute"),"Ç":("C","cedilla")}
alphabet=sorted(set(caps) | {c.lower() for c in caps} | set(marks) | {c.lower() for c in marks} | {"·"})
atlas=Image.new("RGBA",(16*5,((len(alphabet)+15)//16)*9))
lookup={}
for i,letter in enumerate(alphabet):
    x,y=(i%16)*5,(i//16)*9
    upper=letter.upper()
    base,mark=marks.get(upper,(upper,""))
    bits=caps.get(base,0)
    for gy in range(5):
        for gx in range(3):
            if bits & (1<<((4-gy)*3+2-gx)):
                atlas.putpixel((x+gx,y+2+gy),(255,255,255,255))
    for dx,dy in {"grave":[(0,0),(1,1)],"acute":[(2,0),(1,1)],"circ":[(0,1),(1,0),(2,1)],
                  "tilde":[(0,1),(1,0),(2,1)],"cedilla":[(1,7)]}.get(mark,[]):
        atlas.putpixel((x+dx,y+dy),(255,255,255,255))
    if letter=="·":
        atlas.putpixel((x+1,y+4),(255,255,255,255))
    lookup[letter]=dict(rect=[x,y,3,8],advance=4,bearing=[0,0])
atlas.save(ROOT/"art"/"letras.png")
save(ROOT/"art"/"letras.font.json",dict(version=1,atlas="letras.png",line_height=9,
     fallback="?",glyphs=lookup,kerning=[["T","r",-1],["C","o",-1]]))
