"""Original pixel artwork authored on a logical grid, then consumed by the C++ engine."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, math, random, shutil

root=Path(__file__).resolve().parents[1]
out=root/"assets"
out.mkdir(exist_ok=True)
art={}
palettes={
 "jardim":dict(sky=["#8cccd7","#a5dce3","#c5e5d6","#d5dfa3","#bdd28e"],haze="#f4dba0",hill="#83a779",near="#a9c67c",
              grass=["#769f62","#a6c87b","#b5d58c","#e1e6a3"],path=["#c59063","#e2bd81","#f2d59c"],
              leaf=["#355c51","#5d8b5c","#8db462","#c0cc73"],water=["#5e9183","#80ba9d","#cfedcb"],flower="#ee8b62",star="#fff0bb"),
 "rio":dict(sky=["#78b5c0","#8dcbd0","#b5dacf","#acceaf","#8fbd9b"],haze="#d8e9ba",hill="#7cae9a",near="#8ebe9c",
            grass=["#65967c","#8ebc96","#a9ccb0","#d2dfb6"],path=["#9f886d","#baa684","#dbc9a0"],
            leaf=["#2e605a","#4d846d","#74a382","#a2c18c"],water=["#418b9b","#67b8bd","#c5e8d7"],flower="#ffda98",star="#faffd9"),
 "alto":dict(sky=["#23384f","#2b4862","#355c70","#587b85","#739899"],haze="#aeaf9d",hill="#405e6b",near="#6f9994",
             grass=["#456778","#75948f","#8bab96","#b4c2a1"],path=["#8d8680","#b0a48b","#d3bd95"],
             leaf=["#344e60","#426576","#628384","#83a195"],water=["#3e6677","#618a95","#b4d8c9"],flower="#ffcd83",star="#fff0b8")}
def pic(name,size,fn):
 im=Image.new("RGBA",size);fn(ImageDraw.Draw(im),*size)
 file=f"assets/{name}.png"
 im.save(root/file)
 art[name]=file
def polygon(d,pts,c): d.polygon(pts,fill=c)
def sky(p,idx):
 def draw(d,w,h):
  rng=random.Random(190+idx)
  for i,c in enumerate(p["sky"]): d.rectangle([0,i*33,w,i*33+32],fill=c)
  d.rectangle([0,151,w,h],fill=p["near"])
  if idx==2:
   d.ellipse((232,8,258,34),fill="#fff1b6")
   d.ellipse((239,5,261,27),fill=p["sky"][0])
   for i in range(46):
    x=rng.randrange(w);y=rng.randrange(4,70)
    if 230<x<262 and y<35: continue
    d.point((x,y),fill=p["star"] if i%3==0 else p["haze"])
  else:
   for x,y,r in [(24,21,17),(72,14,30),(148,32,20),(267,11,27),(196,9,10)]:
    polygon(d,[(x-r,y+8),(x-r+3,y+4),(x-5,y+4),(x-2,y),(x+8,y),(x+14,y+2),(x+16,y+7),
               (x+r,y+7),(x+r+4,y+10),(x-r,y+10)],"#f6efcb" if idx==0 else "#dcebd1")
   d.rectangle((245,10,256,11),fill="#fcf7bd")
  for base,tone,shift in [(47,p["hill"],0),(66,p["near"],69)]:
   profile=[(x,int(base+math.sin((x+shift)*.028)*9+math.cos((x+shift)*.051)*5)) for x in range(0,w+6,6)]
   polygon(d,profile+[(w,h),(0,h)],tone)
  d.rectangle((0,100,w,h),fill=p["grass"][1])
  for j in range(115):
   x=rng.randrange(w); y=rng.randrange(64,h)
   c=p["grass"][2] if j%3 else p["grass"][0]
   d.line((x,y,x+1+j%4,y),fill=c)
 return draw
def tree(p):
 def draw(d,w,h):
  dark,mid,leaf,hi=p["leaf"]
  polygon(d,[(11,39),(13,28),(10,22),(16,22),(20,14),(23,18),(20,28),(22,39)],"#272538")
  d.line((15,36,16,25,20,20),fill="#8b655c",width=2)
  for x,y,a,b in [(3,13,16,30),(8,7,27,28),(16,9,32,27),(7,20,29,30)]:
   d.ellipse((x,y,a,b),fill=dark)
  for x,y,a,b in [(5,13,16,26),(10,9,25,24),(18,12,30,24),(12,19,26,28)]:
   d.ellipse((x,y,a,b),fill=mid)
  for x,y in [(11,11),(17,10),(8,16),(23,14),(13,21),(24,19),(19,23)]:
   d.line((x,y,x+3,y-1),fill=leaf,width=2);d.point((x,y-1),fill=hi)
  for x,y in [(9,18),(17,17),(26,16),(21,26)]:
   d.point((x,y),fill=p["flower"])
  d.line((9,39,25,39),fill=dark)
 return draw
def tiles(theme,p):
 for style in ("ground","meadow","water","bridge","wall","flowers"):
  def draw(d,w,h):
   dark,mid,hi,moss=p["grass"]; a,b,c=p["path"]; deep,wa,foam=p["water"]
   if style=="ground":
    d.rectangle((0,0,15,15),fill=b)
    d.point((4,8),fill=c);d.point((13,4),fill=c)
   elif style=="meadow":
    d.rectangle((0,0,15,15),fill=mid)
    for x,y in ((3,5),(11,11),(7,2),(13,7)):
     d.line((x,y,x+1,y-1),fill=hi);d.point((x+1,y+1),fill=dark)
   elif style=="water":
    d.rectangle((0,0,15,15),fill=deep)
    for x,y in ((0,3),(7,5),(1,11),(10,12)):
     d.line((x,y,x+5,y),fill=wa);d.point((x+1,y),fill=foam)
   elif style=="bridge":
    d.rectangle((0,0,15,15),fill="#60434b")
    for x in range(0,16,4):
     d.rectangle((x,1,x+2,14),fill="#ae7a68")
     d.line((x+1,2,x+1,13),fill="#d69c7e")
    d.line((0,1,15,1),fill="#ecc088")
    d.line((0,14,15,14),fill="#473549")
   elif style=="wall":
    d.rectangle((0,0,15,15),fill=mid)
    polygon(d,[(1,10),(2,7),(6,7),(8,8),(12,6),(15,9),(15,13),(2,13)],p["leaf"][1])
    polygon(d,[(0,10),(2,6),(6,5),(8,7),(12,5),(15,7),(15,11),(11,12),(9,11),(5,12)],p["leaf"][2])
    d.line((3,7,6,7),fill=p["leaf"][3]); d.point((12,7),fill=p["leaf"][3])
   elif style=="flowers":
    for x,y in [(3,11),(8,9),(12,13)]:
     d.line((x,y,x+1,y-4),fill=dark);d.point((x+1,y-1),fill=moss)
     d.line((x,y-4,x+2,y-4),fill=p["flower"]);d.point((x+1,y-5),fill=p["star"])
  pic(theme+"-"+style,(16,16),draw)
def hero(facing,phase):
 def draw(d,w,h):
  ink="#272238"; shadow="#4f3447"; warm="#dc865f"; pale="#ffe3b1"; cream="#fff1cc"; scarf="#6bc2aa"; green="#397e77"
  s=-1 if facing=="w" else 1
  dx=s if facing in "we" else 0
  bob=phase
  def p(pts,c):polygon(d,[(x,y-bob) for x,y in pts],c)
  if facing in "we":
   p([(12-dx*2,18),(14-dx*4,17),(15-dx*5,12),(16-dx*6,13),(16-dx*5,20),(11-dx*3,21)],shadow)
   p([(15-dx*4,14),(16-dx*5,13),(16-dx*5,17),(14-dx*4,19)],pale)
  for x in (8,14):
   shift=phase * (1 if x==14 else -1)
   d.rectangle((x+shift,18,x+shift+3,22),fill=ink)
   d.point((x+1+shift,21),fill="#a66c5b")
  p([(7,13),(16,13),(20,20),(16,21),(8,20),(5,17)],ink)
  p([(8,14),(15,14),(18,19),(7,19)],green)
  p([(7,14),(16,14),(17,16),(7,16)],scarf)
  p([(8,15),(5-dx,18),(4-dx,17),(5,14)],"#9ee5c5")
  p([(4,11),(5,4),(9,6),(14,6),(19,3),(20,10),(18,14),(14,16),(7,15)],ink)
  p([(6,10),(6,6),(9,8),(14,7),(18,5),(18,11),(16,14),(9,14)],warm)
  p([(6,7),(8,8),(6,10)],"#f9b293");p([(16,8),(18,6),(18,9)],"#f9b293")
  if facing!="n":
   p([(6+dx,11),(10+dx,12),(13+dx,12),(17+dx,10),(17+dx,13),(14+dx,15),(8+dx,14)],pale)
   for x in ([9,15] if facing=="s" else [12+dx*3]):
    d.line((x,10-bob,x,11-bob),fill=ink)
    d.point((x-1,12-bob),fill="#eb987d")
   d.point((12+dx*3,13-bob),fill=shadow)
   d.point((12+dx*3,14-bob),fill=cream)
  else:
   d.line((8,12-bob,16,12-bob),fill="#bf685b")
  p([(9,6),(10,3),(15,3),(16,5),(13,7)],green)
  d.point((13,3-bob),fill=scarf)
 return draw
for facing in "snew":
 for frame in (0,1): pic("hero-"+facing+str(frame),(24,23),hero(facing,frame))
def friend(p,index):
 def draw(d,w,h):
  ink="#25243a";fur=["#c494a7","#93bfaa","#baace2"][index]
  if index==0:
   d.ellipse((1,8,21,20),fill=ink);d.ellipse((3,10,19,18),fill=fur)
   d.ellipse((4,1,9,13),fill=ink);d.ellipse((6,3,8,11),fill="#efbec4")
   d.ellipse((13,1,17,13),fill=ink);d.ellipse((14,3,16,11),fill="#efbec4")
  elif index==1:
   d.ellipse((2,8,20,20),fill=ink);d.ellipse((3,9,19,18),fill=fur)
   d.ellipse((5,4,9,10),fill=ink);d.ellipse((13,4,17,10),fill=ink)
   d.point((7,6),fill=fur);d.point((15,6),fill=fur)
  else:
   polygon(d,[(10,9),(3,2),(1,5),(3,14),(8,17),(13,17),(19,13),(21,4),(17,2),(13,8)],ink)
   polygon(d,[(8,8),(3,4),(4,12),(8,15),(11,14),(13,15),(18,11),(19,4),(14,7)],fur)
   d.line((9,7,7,3),fill="#f6cbaa");d.line((12,7,14,3),fill="#f6cbaa")
  d.ellipse((6,10,16,18),fill="#fff1d0")
  for x in (8,13): d.point((x,12),fill=ink);d.point((x,14),fill="#e5a3a2")
  d.point((11,15),fill=ink)
  d.point((10,18),fill=p["flower"]);d.point((12,18),fill=p["star"])
 return draw
for index,(name,p) in enumerate(palettes.items()):
 pic(name+"-sky",(320,180),sky(p,index));tiles(name,p)
 pic(name+"-tree",(34,40),tree(p));pic(name+"-friend",(22,21),friend(p,index))
def machine(name):
 def draw(d,w,h):
  ink="#28263b"; ash="#684d5d"; metal="#bf896d"; gold="#ffcf80"; flame="#fff7cf"; glass="#a5ded3"
  if name.startswith("door"):
   polygon(d,[(0,22),(0,11),(4,3),(10,0),(18,0),(24,4),(27,11),(27,22),(23,22),(23,12),(20,7),(16,5),(11,5),(6,9),(4,14),(4,22)],ink)
   d.arc((2,2,25,24),180,356,fill=metal,width=3)
   d.line((1,13,1,21),fill=ash,width=2);d.line((25,13,25,21),fill=ash,width=2)
   if name=="door-on":
    d.arc((4,5,23,23),181,360,fill=gold,width=2)
    d.line((7,14,7,21),fill=gold);d.line((20,14,20,21),fill=gold)
    for x,y in [(9,8),(16,12),(13,16),(17,19),(11,20)]: d.point((x,y),fill=glass)
   else: d.line((4,17,23,17),fill=ash,width=2)
  elif name=="memory":
   polygon(d,[(5,1),(9,5),(5,10),(1,5)],ink)
   polygon(d,[(5,2),(8,5),(5,8),(2,5)],glass);d.line((4,5,5,3),fill=flame)
  elif name.startswith("mirror"):
   polygon(d,[(2,14),(3,11),(6,10),(6,4),(10,4),(10,10),(14,11),(15,14)],ink)
   d.rectangle((4,12,13,13),fill=ash);d.line((7,6,7,11),fill=metal)
   a,b=((3,11),(12,2)) if name.endswith("slash") else ((3,2),(12,11))
   d.line((*a,*b),fill=ink,width=5)
   d.line((*a,*b),fill=metal,width=3)
   d.line((*a,*b),fill=glass,width=1)
   d.point(b,fill=flame)
  else:
   lit=name!="target-off"
   d.rectangle((1,12,14,15),fill=ink);d.rectangle((4,2,11,13),fill=ink)
   d.rectangle((5,4,10,11),fill=gold if lit else ash)
   d.line((2,13,13,13),fill=metal);d.point((8,3),fill=glass)
   if lit:
    polygon(d,[(7,10),(6,8),(8,5),(9,8),(8,10)],flame)
    d.point((12,6),fill=gold);d.point((2,7),fill=gold)
 return draw
for n in ("door-off","door-on","mirror-slash","mirror-back","emitter","target-off","target-on","memory"):
 size=(28,23) if n.startswith("door") else (11,11) if n=="memory" else (16,16)
 pic(n,size,machine(n))
def brand(d,w,h):
 # A four-point lantern over a wreath of branches. Drawn as reusable pixel geometry.
 d.ellipse((6,4,51,48),outline="#8e6459",width=1)
 for s in (-1,1):
  for i in range(5):
   x=28+s*(8+i*2);y=46-4*i
   d.line((x,y,x+s*3,y-3),fill="#76af97",width=1);d.point((x+s*3,y-4),fill="#d1d1a5")
 polygon(d,[(28,5),(32,16),(45,26),(32,32),(28,44),(25,34),(12,27),(24,21)],"#bc775a")
 polygon(d,[(28,8),(31,20),(40,26),(31,29),(28,39),(25,30),(16,27),(25,23)],"#ffc575")
 polygon(d,[(28,17),(30,23),(35,26),(30,28),(28,34),(26,28),(22,26),(26,24)],"#fff1bd")
 d.point((18,15),fill="#f3d8aa");d.point((40,16),fill="#ffd892");d.point((41,34),fill="#f3d8aa")
def motif(d,w,h):
 polygon(d,[(2,13),(10,6),(18,11),(13,18),(5,17)],"#376b62")
 polygon(d,[(8,13),(12,9),(17,11),(12,15)],"#87c69a")
 d.line((0,20,9,13),fill="#ba8c68")
pic("brand",(57,52),brand)
pic("motif",(20,22),motif)
font=Path(__file__).resolve().parents[3]/"demos/studio/art"
for name in ("letras.png","letras.font.json"): shutil.copyfile(font/name,out/name)
def barn(d,w,h):
    # This roof and its fence only appear in Jardim.
    d.rectangle((13,28,49,57),fill="#edce91")
    d.rectangle((45,28,49,56),fill="#b28961")
    polygon(d,[(2,30),(30,5),(53,27),(50,32),(29,13),(8,33)],"#704f4e")
    polygon(d,[(3,27),(30,4),(53,25),(49,28),(30,11),(9,30)],"#bf7354")
    polygon(d,[(13,23),(30,10),(46,24),(46,29),(13,29)],"#c48a60")
    for x,y in [(14,25),(18,21),(22,17),(29,13),(36,17),(39,21)]:
        d.line((x,y,x+6,y),fill="#ef9a66")
    d.rectangle((26,22,33,29),fill="#78595a")
    d.rectangle((28,23,31,26),fill="#f9db99")
    d.rectangle((20,39,28,48),fill="#775a4b")
    d.rectangle((22,40,27,45),fill="#8fced0")
    d.line((24,40,24,46),fill="#efe0a6")
    d.rectangle((35,39,43,57),fill="#a36550")
    d.line((36,41,36,55),fill="#d59360")
    d.point((41,51),fill="#ffecaf")
    d.rectangle((32,57,46,59),fill="#a78971")
    d.line((7,55,21,55),fill="#af875d")
    for x in (7,11,15,19):
        d.rectangle((x,51,x+1,57),fill="#f5d69a")
    d.line((10,50,19,50),fill="#b99570")
    for x,y in [(8,60),(12,60),(16,62),(53,53),(54,56)]:
        d.line((x,y,x,y-5),fill="#779363");d.point((x,y-5),fill="#f48a67")
def cascade(d,w,h):
    polygon(d,[(0,12),(9,5),(20,1),(40,8),(49,23),(40,36),(46,70),(30,82),(0,81)],"#4a777a")
    polygon(d,[(0,12),(10,7),(20,3),(26,8),(36,12),(43,23),(31,31),(16,35),(5,37),(0,30)],"#8bb7a3")
    polygon(d,[(13,13),(22,11),(29,13),(29,19),(24,32),(22,46),(28,61),(31,76),(14,79),(5,75),(10,62),(13,49),(10,35)],"#56aeb5")
    polygon(d,[(15,15),(21,14),(22,25),(18,39),(17,52),(20,66),(18,74),(11,75),(13,58),(14,45),(13,32)],"#9fd5ce")
    polygon(d,[(20,17),(23,16),(22,29),(22,34),(18,48),(17,45),(19,32)],"#d9f1dc")
    d.ellipse((0,62,41,90),fill="#479fae")
    d.arc((5,64,35,77),0,180,fill="#d4edcc",width=2)
    d.arc((6,69,33,83),0,180,fill="#91d4ce",width=1)
    d.arc((4,75,41,90),-14,140,fill="#78bdc1",width=1)
    for x,y in [(6,70),(13,68),(22,67),(27,65),(31,73),(10,83),(35,82),(19,86)]:
        d.point((x,y),fill="#e4f1cd")
    for x,y in [(1,46),(30,37),(35,52),(43,33),(35,46),(3,28)]:
        d.line((x,y,x+5,y-2),fill="#a9c498")
def observatory(d,w,h):
    polygon(d,[(5,58),(15,18),(29,7),(52,6),(67,13),(74,29),(72,56),(58,67),(7,70)],"#3f5d6e")
    polygon(d,[(11,49),(18,20),(31,11),(49,10),(62,16),(66,31),(61,57),(37,62),(8,63)],"#75988e")
    d.rectangle((31,34,56,60),fill="#a8a195")
    d.rectangle((48,34,55,60),fill="#7d8c8d")
    d.rectangle((31,33,57,36),fill="#695d5a")
    polygon(d,[(29,33),(31,27),(35,20),(42,17),(49,19),(55,24),(58,32)],"#ce8e70")
    polygon(d,[(33,30),(35,24),(39,21),(44,20),(48,22),(51,26),(51,30)],"#efbf8d")
    d.line((31,32,57,32),fill="#f8d294")
    d.rectangle((39,45,46,58),fill="#3c6675")
    d.point((44,53),fill="#ffe197")
    d.line((40,23,57,10),fill="#ffe2aa",width=2)
    polygon(d,[(55,9),(65,4),(68,8),(59,15)],"#a47567")
    d.line((57,9,64,5),fill="#f5c88e")
    for x,y in [(20,19),(26,10),(12,51),(22,60),(64,46),(62,52),(6,62)]:
        d.line((x,y,x+4,y-1),fill="#aec5ba")
pic("jardim-vista",(57,64),barn)
pic("rio-vista",(49,90),cascade)
pic("alto-vista",(75,70),observatory)

def lettering(d,w,h):
    # Wordmark hand-spaced around the stepped center strokes of M and E.
    letters=["1000010000100001000011111","1000110001100011000101110",
             "1000111011101011000110001","1111110000111101000011111"]
    for j,bits in enumerate(letters):
      for i,c in enumerate(bits):
       if c!="1":continue
       x=5+j*24+(i%5)*4;y=3+(i//5)*4
       d.rectangle((x-2,y-1,x+5,y+6),fill="#4b5e45")
      for i,c in enumerate(bits):
       if c!="1":continue
       x=5+j*24+(i%5)*4;y=3+(i//5)*4
       d.rectangle((x,y,x+3,y+3),fill="#ed9a61" if i>=15 else "#fff0b6")
    for x,y in [(0,10),(2,9),(100,10),(101,8)]:
       d.point((x,y),fill="#fff0b6")
pic("wordmark",(104,27),lettering)

def paper(d,w,h):
    polygon(d,[(0,3),(3,0),(18,0),(21,3),(21,14),(18,17),(3,17),(0,14)],"#8b7959")
    polygon(d,[(1,3),(3,1),(18,1),(20,3),(20,14),(18,16),(3,16),(1,14)],"#fff1ce")
    d.line((3,2,18,2),fill="#fff9df")
    d.line((3,15,18,15),fill="#e6c997")
    d.point((3,3),fill="#dbbc8e");d.point((18,3),fill="#dbbc8e")
    d.point((18,14),fill="#b99c72");d.point((3,14),fill="#b99c72")
    d.point((7,9),fill="#f6e5bd")
pic("paper",(22,18),paper)
art.pop("paper")

def traveller(d,w,h):
    # Full-body key art, with a hood fixing the asymmetrical silhouette.
    darkest="#495644";rim="#6b5647";fur="#db885f";mark="#ac654e";warm="#f7ac71";ivory="#fff0bc"
    d.ellipse((5,48,58,58),fill="#8fa36f")
    polygon(d,[(21,42),(8,34),(3,36),(6,46),(16,51),(30,48)],rim)
    polygon(d,[(20,41),(9,36),(5,37),(9,44),(17,48),(25,46)],warm)
    polygon(d,[(8,36),(5,37),(7,42),(12,43),(13,40)],ivory)
    polygon(d,[(20,23),(45,24),(56,46),(52,53),(19,53),(13,45)],darkest)
    polygon(d,[(21,28),(42,29),(51,45),(49,50),(19,50),(17,42)],"#5e916a")
    polygon(d,[(20,32),(42,31),(45,36),(39,42),(31,38),(19,42),(16,37)],"#a7c981")
    polygon(d,[(11,24),(12,4),(26,10),(37,9),(48,5),(52,18),(50,30),(38,39),(23,38),(14,32)],darkest)
    polygon(d,[(14,24),(15,8),(25,13),(36,12),(47,8),(49,20),(47,31),(38,36),(24,35),(16,30)],fur)
    polygon(d,[(16,12),(16,19),(20,17),(22,15)],"#f5aa8a")
    polygon(d,[(44,12),(46,10),(47,17),(44,18)],"#f5aa8a")
    polygon(d,[(15,26),(22,24),(26,29),(35,30),(44,24),(48,25),(46,31),(37,36),(25,36),(17,31)],ivory)
    d.rectangle((23,22,25,25),fill=darkest);d.rectangle((39,22,41,25),fill=darkest)
    d.rectangle((21,27,25,28),fill="#ec937f");d.rectangle((39,27,43,28),fill="#ec937f")
    d.line((30,29,33,29),fill=rim,width=2);d.point((32,33),fill=mark)
    polygon(d,[(23,13),(24,7),(29,4),(41,4),(43,10),(38,12),(30,11),(25,15)],"#6d986b")
    d.line((27,7,35,6),fill="#aac983")
    d.rectangle((41,43,50,53),fill=rim)
    d.rectangle((43,45,48,50),fill="#ffe497")
    d.point((46,46),fill="#fff8d8")
    d.rectangle((21,53,28,56),fill=rim);d.rectangle((40,52,46,56),fill=rim)
pic("traveller",(63,60),traveller)
art.pop("traveller")
art.pop("wordmark")
def charm(d,w,h):
 for y in range(h):
  for x in range(w):
   edge=abs(x-4)+abs(y-4)
   if edge<=5:
    d.point((x,y),fill=(240+x,y*4+159,91+y*5,255 if edge<=2 else max(35,235-37*edge)))
 d.point((4,3),fill=(255,244,185,255))
pic("charm-source",(9,9),charm)
art.pop("charm-source")
art["hero-charm"]="assets/charm/asset.json"
(out/"charm.import.json").write_text(json.dumps({"version":2,"id":"lume-charm","author":"Original Pixel Engine fixture","license":"MIT","palette":["#ffe8a3","#95dabc"]},indent=2)+"\n")
game=json.loads((root/"design.json").read_text())
game["art"]=art
game["font"]="assets/letras.font.json"
game["interface"]="interface.json"
(root/"campaign.json").write_text(json.dumps(game,ensure_ascii=False,indent=2)+"\n")
