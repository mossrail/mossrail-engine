"""Author the native proof for the composition, dialogue and review APIs."""
import json
import math
from pathlib import Path
import random
import shutil
import struct
import wave

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "fixtures/workshop"
ABC = "0123456789ABCDEFGHIJKLMNOPQRSTUV"
PALETTE = [
    "#1e2824", "#314037", "#465943", "#60764b", "#798d50", "#97a55a",
    "#c1bd76", "#dad089", "#483830", "#66503b", "#8b6646", "#ae8457",
    "#c29c66", "#dfb879", "#f3d397", "#fff1c3", "#652f2b", "#884236",
    "#b25a40", "#d17650", "#e89761", "#356259", "#477c68", "#61a185",
    "#87b795", "#b3d0a5", "#20454f", "#2e6470", "#43828b", "#62a2a2",
    "#92c6bc", "#c7e2cf",
]


def save(file, data):
    (OUT / file).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


class Grid:
    def __init__(self, w, h, base="."):
        self.w, self.h = w, h
        self.rows = [[base] * w for _ in range(h)]

    def put(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.rows[y][x] = c

    def rect(self, x, y, w, h, c):
        for row in range(y, y + h):
            for col in range(x, x + w):
                self.put(col, row, c)

    def poly(self, points, c):
        for y in range(max(0, min(p[1] for p in points)), min(self.h, max(p[1] for p in points))):
            cuts = []
            for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
                if (y0 > y + .5) != (y1 > y + .5):
                    cuts.append(x0 + (y + .5 - y0) * (x1 - x0) / (y1 - y0))
            cuts.sort()
            for left, right in zip(cuts[::2], cuts[1::2]):
                for x in range(math.ceil(left - .5), math.ceil(right - .5)):
                    self.put(x, y, c)

    def ellipse(self, x, y, w, h, c):
        for yy in range(y - h, y + h + 1):
            for xx in range(x - w, x + w + 1):
                if (xx - x) ** 2 / w ** 2 + (yy - y) ** 2 / h ** 2 <= 1:
                    self.put(xx, yy, c)

    def rows_text(self):
        return ["".join(row) for row in self.rows]


def cel(name, grid, pivot=(0, 0), kind="sprite"):
    save(name + ".json", {
        "version": 2 if max(grid.w, grid.h)>128 else 1, "id": name, "kind": kind, "palette": PALETTE,
        "size": [grid.w, grid.h], "layers": [{"id": "art"}],
        "cels": {"ink": grid.rows_text()},
        "frames": [{"id": "still", "duration": 1, "pivot": list(pivot),
                    "hitbox": [0, 0, 1, 1], "cels": {"art": "ink"}}],
    })


def bank(site):
    g = Grid(320, 180, "3" if site == "kiln" else "V")
    if site == "kiln":
        land = [(0, 0), (239, 0), (239, 31), (229, 44), (235, 77),
                (225, 98), (231, 120), (218, 140), (211, 180), (0, 180)]
        shore = [(239, 0), (320, 0), (320, 180), (211, 180), (218, 140),
                 (231, 120), (225, 98), (235, 77), (229, 44), (239, 31)]
        g.poly(shore, "R")
        g.poly([(245, 0), (320, 0), (320, 180), (221, 180), (225, 142), (240, 120),
                (231, 98), (242, 77), (235, 44), (245, 31)], "S")
        for x, y, w, h in [(12, 32, 60, 41), (138, 41, 48, 37), (44, 124, 54, 27),
                           (130, 148, 52, 21), (199, 105, 36, 12), (40, 66, 24, 21)]:
            g.ellipse(x, y, w, h, "4")
        road = [(0, 147), (36, 141), (76, 134), (102, 123), (111, 113), (120, 96),
                (147, 89), (159, 100), (142, 119), (133, 131), (113, 143),
                (77, 152), (37, 158), (0, 165)]
        g.poly(road, "A")
        g.poly([(0, 151), (39, 144), (78, 137), (107, 125), (118, 113), (126, 99),
                (142, 96), (147, 103), (133, 119), (128, 130), (105, 140), (70, 149),
                (36, 155), (0, 162)], "C")
        for x, y in [(244, 40), (236, 90), (230, 121), (222, 146), (263, 115), (285, 146)]:
            g.ellipse(x, y, 8, 3, "Q")
            g.ellipse(x-1, y-1, 5, 2, "P")
        route = [[14, 154], [60, 146], [100, 136], [125, 119], [138, 102]]
    else:
        land = [(0, 0), (320, 0), (320, 180), (230, 180), (222, 154),
                (224, 127), (208, 99), (164, 88), (138, 61), (88, 64),
                (67, 46), (48, 54), (0, 46)]
        shore = [(0, 46), (48, 54), (67, 46), (88, 64), (138, 61), (164, 88),
                 (208, 99), (224, 127), (222, 154), (230, 180), (0, 180)]
        g.poly(shore, "R")
        g.poly([(0, 53), (48, 61), (67, 53), (89, 71), (135, 68), (158, 95),
                (202, 106), (217, 130), (214, 156), (224, 180), (0, 180)], "S")
        for x, y, w, h in [(207, 44, 53, 33), (307, 50, 31, 34), (269, 144, 42, 37),
                           (91, 20, 43, 23), (138, 35, 31, 17)]:
            g.ellipse(x, y, w, h, "P")
        road = [(109, 0), (135, 0), (146, 24), (173, 37), (213, 38), (225, 50),
                (230, 63), (270, 75), (295, 109), (320, 105), (320, 130),
                (292, 133), (273, 115), (254, 93), (226, 87), (208, 69),
                (191, 58), (159, 56), (127, 41), (119, 17)]
        g.poly(road, "9")
        g.poly([(116, 0), (130, 0), (142, 28), (172, 41), (212, 43), (223, 57), (228, 67),
                (264, 80), (290, 113), (320, 112), (320, 123), (295, 127), (276, 109),
                (259, 89), (228, 82), (211, 64), (194, 52), (160, 51), (132, 36)], "B")
        route = [[122, 7], [136, 31], [175, 47], [206, 51], [223, 71], [258, 84], [274, 96], [281, 106], [289, 115], [309, 121]]
    seeded = random.Random(72 if site == "kiln" else 85)
    for _ in range(1600):
        x, y = seeded.randrange(320), seeded.randrange(180)
        old = g.rows[y][x]
        if old in "34P":
            c = seeded.choice({"3": "244", "4": "3355", "P": "OOQ"}[old])
            g.put(x, y, c)
            if x+1 < g.w and g.rows[y][x+1] == old and seeded.randrange(3) == 0:
                g.put(x+1, y, c)
        elif old in "BC" and seeded.randrange(3) == 0:
            g.put(x, y, "D" if old == "C" else "C")
        elif old == "S" and seeded.randrange(3) == 0:
            for i in range(seeded.randrange(2, 10)):
                if x + i < 320 and g.rows[y][x+i] == "S":
                    g.put(x+i, y, seeded.choice("STT"))
    for x,y in ([(245, 28),(244, 69),(242, 119),(222, 167),(255, 81),(277, 137)]
                if site=="kiln" else [(33, 65),(105, 78),(167, 101),(192, 109),(208, 135),(217, 161)]):
        for ox, up in [(-3,4),(0,7),(2,5)]:
            for d in range(up):
                g.put(x+ox+d//4,y-d,"P" if d>2 else "Q")
            g.put(x+ox+(up-1)//4,y-up,"6")
        g.rect(x-5,y+1,13,1,"T")
        g.rect(x+3,y+3,8,1,"T")
    cel(site + "-ground", g)
    return land, shore, road, route


def building(name, tall):
    g = Grid(105, 87)
    width = 66 if tall else 95
    x = (105 - width) // 2
    g.ellipse(53, 79, 47 if not tall else 39, 6, "2" if not tall else "P")
    if tall:
        g.rect(80, 44, 14, 33, "8")
        g.ellipse(87, 64, 12, 14, "8")
        g.ellipse(87, 64, 9, 11, "A")
        g.ellipse(87, 64, 6, 8, "9")
        g.rect(85, 55, 3, 18, "C")
        g.rect(79, 63, 14, 2, "B")
    g.rect(x+8, 46, width-16, 33, "8")
    g.rect(x+9, 47, width-18, 27, "B" if tall else "C")
    g.rect(x+9, 74, width-18, 4, "9")
    g.rect(x+11, 49, 4, 26, "A")
    g.rect(x+width-16, 49, 4, 26, "A")
    if not tall:
        g.rect(69, 9, 10, 22, "G")
        g.rect(70, 9, 6, 20, "H")
        g.rect(68, 7, 12, 3, "J")
        g.rect(70, 12, 6, 1, "I")
    roof = [(x, 49), (x+width//2, 12 if tall else 21), (x+width, 49),
            (x+width-3, 53), (x+3, 53)]
    g.poly(roof, "G" if not tall else "Q")
    g.poly([(x+4, 48), (x+width//2, 14 if tall else 23), (x+width-4, 48)], "I" if not tall else "R")
    g.poly([(x+4, 48), (x+width//2, 14 if tall else 23), (x+width//2+10, 48)], "J" if not tall else "S")
    for y in range(23, 48, 5):
        for col in range(x, x+width, 7):
            col += y % 3
            for dx in range(5):
                if g.rows[y][col+dx] in ("I", "J", "R", "S"):
                    g.put(col+dx, y, "H" if not tall else "Q")
            if g.rows[y-2][col] in ("I", "J", "R", "S"):
                g.put(col, y-2, "K" if not tall else "T")
    g.rect(46, 61, 15, 18, "8")
    g.rect(48, 60, 11, 16, "9")
    g.rect(49, 64, 8, 9, "G")
    g.put(56, 69, "D")
    for bx in ([22, 68] if not tall else [32, 64]):
        g.rect(bx-1, 54, 11, 12, "9")
        g.rect(bx, 55, 9, 9, "D")
        g.rect(bx+1, 56, 7, 3, "F")
        g.rect(bx+4, 55, 1, 9, "A")
        g.rect(bx, 60, 9, 1, "B")
    g.rect(42, 78, 23, 3, "9")
    g.rect(40, 81, 27, 2, "A")
    cel(name, g, (53, 81))


def trees():
    for name, circles in {
        "pear": [(24, 14, 12, 11), (13, 23, 12, 10), (36, 23, 11, 13), (23, 29, 18, 13)],
        "willow": [(17, 14, 14, 10), (31, 15, 14, 12), (12, 26, 11, 15), (36, 24, 13, 17), (24, 23, 11, 11)],
    }.items():
        g = Grid(50, 57)
        g.ellipse(26, 53, 19, 4, "2")
        g.poly([(21, 53), (23, 30), (25, 21), (28, 29), (30, 53), (32, 54), (19, 54)], "8")
        g.rect(24, 34, 3, 18, "A")
        for x, y, w, h in circles:
            g.ellipse(x, y, w, h, "2")
            g.ellipse(x-1, y-2, max(2,w-2), h-2, "3" if name == "pear" else "P")
            g.ellipse(x-2, y-4, max(2,w-5), h-4, "4" if name == "pear" else "Q")
            g.ellipse(x-4, y-6, max(2,w-7), h-7, "5" if name == "pear" else "R")
        for x, y in ([(17, 23), (34, 18), (24, 33), (34, 29)] if name == "pear" else [(8, 27), (40, 28), (12, 31), (35, 32)]):
            g.rect(x, y, 2, 5 if name == "willow" else 2, "Q" if name == "willow" else "K")
            g.put(x, y-1, "5" if name == "pear" else "S")
        cel(name, g, (25, 53))


def props():
    for name in ("jars", "net"):
        g = Grid(28, 22)
        g.ellipse(14, 19, 12, 2, "2")
        if name == "jars":
            for x, y, w in ((8, 14, 4), (16, 11, 5), (22, 16, 3)):
                g.ellipse(x, y+2, w, 4, "G")
                g.ellipse(x-1, y+1, w-1, 3, "J")
                g.rect(x-2, y-3, 4, 1, "K")
                g.put(x-2, y, "D")
        else:
            g.rect(5, 2, 2, 16, "A")
            g.rect(22, 2, 2, 16, "A")
            g.rect(6, 3, 16, 1, "C")
            for k in range(4, 18, 4):
                for y in range(5, 15):
                    g.put(6+k+(y%4-2), y, "B")
            g.rect(6, 15, 16, 1, "9")
        cel(name, g, (14, 19))


def rectangles(x, y, w, h):
    return [[x, y], [x+w, y], [x+w, y+h], [x, y+h]]


def scene(site, is_night=False):
    land, shore, road, route = bank(site)
    at = [135, 99] if site == "kiln" else [230, 50]
    trees_at = ([[37, 88], [88, 75], [189, 72], [42, 142], [177, 149], [206, 127]]
                if site == "kiln" else [[52, 45], [91, 55], [172, 43], [302, 81], [260, 139], [295, 167]])
    building_mask = rectangles(at[0]-30, at[1]-50, 61, 44)
    # The foreground paths remain open even on a monochrome monitor.
    mast = [(at[0]-32, at[1]-47), (at[0], at[1]-72), (at[0]+32, at[1]-47)]
    areas = [
        dict(id="land", role="ground", polygons=[land]),
        dict(id="water", role="water", polygons=[shore]),
        dict(id="trail", role="route", polygons=[road]),
        dict(id="canopy", role="mass", polygons=[rectangles(x-12, y-35, 24, 23) for x, y in trees_at]),
        dict(id="workshop", role="landmark", polygons=[building_mask, mast], occluder=True),
        dict(id="reed-props", role="prop", polygons=[rectangles(3, 3, 1, 1)]),
    ]
    # Occupancy masks are spatially authored independently of decorative pixels.
    data = {
        "version": 1, "ticks": 24, "capture": 16, "scale": 1, "seed": 77,
        "palette": PALETTE, "background": 0, "ink": 15, "fog": 2,
        "layers": [{"asset": site+"-ground.json", "at": [0, 0], "order": -20}],
        "composition": {
            "materials": areas, "lighting": is_night, "route": route, "route_contrast": 5,
            "transitions": [{"from":"water","to":"land","depth":2,"color":22}],
            "zones": [
                {"id": "workbench", "rect": [at[0]-66, at[1]-40, 132, 82], "max": 8, "min": 2},
                {"id": "rest-edge", "rect": [0, 164, 209, 16], "max": 0},
            ],
            "families": {
                "bankside": ["pear.json", "willow.json"],
                "workshop": ["kiln.json","mill.json"],
                "tools": ["jars.json","net.json"],
            },
            "placements": [
                {"id": f"tree-{i}", "family": "bankside", "at": pos,
                 "purpose": "Enquadra a margem e filtra a vista", "order": 0}
                for i, pos in enumerate(trees_at)
            ] + [
                {"id":"landmark","family":"workshop","variant":int(site!="kiln"),"purpose":"Define o ofício da margem","at":at,"order":1},
                {"id":"supply","family":"tools","variant":int(site!="kiln"),"purpose":"Revela o trabalho antes de qualquer linha de diálogo",
                 "at":[at[0]+39,at[1]+11],"order":2,"material":"reed-props"},
            ],
            "lights": [{
                "id": "service-lamp", "purpose": "Aponta a entrega à entrada da oficina",
                "at": [at[0]+7,at[1]+6], "radius": 56, "color": 14,
                "strength": .62, "materials": ["land","trail","workshop","reed-props"],
            }],
        },
        "audio":{
            "zones": [{"id":"river", "at":[0,0], "size":[320,180], "wav":"bank-loop.wav",
                       "gain": .22, "seam_samples": 480, "fade_ms": 60}],
            "duck": {"source": "sfx","target":"ambience","amount":.65,"attack":.001,"release":.15},
            "cues": {"trade": [{"bus":"sfx","sfx":"trade.json","gain":.8}]},
        },
        "effects":[{"tick":8,"cue":"trade"}],
    }
    save(site + ".scene.json", data)


def rabbit(view, variant=0):
    g=Grid(36,36)
    if view=="side":
        g.ellipse(14,27,8,6,"8")
        g.ellipse(15,26,7,6,"R")
        g.ellipse(9,25,4,4,"D")
        g.rect(13,30,11,4,"9")
        g.rect(19,5,4,12,"9")
        g.rect(23,7,5,11,"A")
        g.rect(24,8,2,8,"K")
        g.ellipse(20,19,9,8,"9")
        g.ellipse(21,19,7,7,"E")
        g.ellipse(25,22,5,3,"F")
        g.rect(24,17,2,3,"8")
        g.put(28,21,"I")
        g.rect(17,25,10,2,"I")
        g.rect(16,26,4,4,"J")
    else:
        g.ellipse(18,27,9 if not variant else 11,6,"8")
        g.ellipse(18,27,8 if not variant else 10,6,"R" if not variant else "I")
        g.rect(10,30,6,4,"9")
        g.rect(20,30,6,4,"9")
        if not variant:
            g.rect(12,4,5,15,"9")
            g.rect(21,5,5,14,"9")
            g.rect(13,6,3,10,"K")
            g.rect(22,7,3,9,"K")
        else:
            g.ellipse(9,14,6,4,"A")
            g.ellipse(27,14,6,4,"A")
            g.rect(13,4,10,5,"R")
            g.rect(11,8,14,3,"P")
        g.ellipse(18,20,11,8,"9")
        g.ellipse(18,20,10,7,"E")
        g.rect(9,25,18,2,"I" if not variant else "R")
        if view=="back":
            g.ellipse(18,29,4,4,"F")
            g.rect(22,23,3,7,"J")
        else:
            g.rect(13,17,2,3,"8")
            g.rect(21,17,2,3,"8")
            g.put(12,21,"K")
            g.put(24,21,"K")
            g.rect(17,21,2,1,"H")
            g.put(18,23,"9")
    return g


def cast():
    for variant, name in enumerate(("lino", "aldea")):
        for facing in ("front","side","back"):
            cel(name+"-"+facing,rabbit(facing,variant),(18,32))
    save("lino.rig.json",{
        "version":1,"family":"biped","assets":{"body":"lino-side.json"},
        "bones":[{"id":"root","offset":[0,0]}],
        "parts":[{"id":"body","asset":"body","bone":"root","order":0,"offset":[0,0]}],
        "anchors":{"support":{"bone":"root","offset":[3,1]}},
        "clips":{"receive":{"ticks":13,"loop":False,
                            "parts":{"body":[{"tick":0,"squash":0},{"tick":5,"squash":-3},
                                               {"tick":10,"squash":2},{"tick":12,"squash":0}]}}}
    })
    save("lino.review.json",{"version":1,"rig":"lino.rig.json","clip":"receive","palette":PALETTE,
                             "views":{face:"lino-"+face+".json" for face in ("front","side","back")},
                             "origin":[160,119],"marks":["Duas orelhas altas separadas por um pixel de luz",
                                                          "Lenço quadrado cai do lado contrário da cauda"],
                             "contacts":[{"anchor":"support","from":0,"until":12,"tolerance":1}]})
    for site,route in (("kiln",[[107,123],[134,106],[143,101]]),("mill",[[166,46],[192,51],[221,69]])):
        path=OUT/(site+".scene.json")
        data=json.loads(path.read_text())
        data["composition"]["materials"].append({"id":"courier","role":"prop","polygons":[rectangles(2,2,1,1)]})
        data["actors"]=[{"id":"lino","rig":"lino.rig.json","clip":"receive","at":route[0],
                        "material":"courier","contact_shadow":True,"order":4,
                        "keys":[{"tick":0,"at":route[0]},{"tick":12,"at":route[1]},{"tick":23,"at":route[2]}]}]
        save(path.name,data)


def walk():
    body=rabbit("side")
    for y in range(30,body.h):
        body.rows[y]=["."]*body.w
    cel("lino-walk-body",body,(18,27))
    leg=Grid(5,8)
    leg.rect(1,0,3,7,"9")
    leg.rect(1,0,1,6,"A")
    cel("lino-leg",leg,(2,0))
    shoe=Grid(8,5)
    shoe.rect(1,1,4,3,"8")
    shoe.rect(4,2,3,2,"8")
    shoe.rect(2,1,3,1,"B")
    cel("lino-shoe",shoe,(3,3))
    bones=[{"id":"root","offset":[0,0]}]
    parts=[{"id":"body","asset":"body","bone":"root","offset":[0,0],"order":5}]
    anchors={}
    contacts=[]
    tracks={"root":[{"tick":0,"offset":[0,0]},{"tick":6,"offset":[0,-1]},{"tick":11,"offset":[0,0]},
                    {"tick":17,"offset":[0,-1]},{"tick":23,"offset":[0,0]}]}
    orientation={}
    for i,side in enumerate(("near","far")):
        chain=[side+"-"+joint for joint in ("hip","knee","toe")]
        for n,bone in enumerate(chain):
            bones.append({"id":bone,"parent":"root" if n==0 else chain[n-1],
                          "offset":[2 if i==0 else -2,0] if n==0 else [0,5]})
            parts.append({"id":bone,"bone":bone,"asset":"leg" if n<2 else "shoe",
                          "offset":[0,0],"order":2 if i==0 else 0})
        anchors[side]={"bone":chain[-1],"offset":[0,0]}
        contacts.append({"id":side,"bones":chain,"from":12*i,"until":12*i+11,
                         "target":[161+9*i,127],"space":"world","bend":-1})
        start=12 if i==0 else 0
        tracks[chain[0]]=[{"tick":start,"angle":35},{"tick":start+5,"angle":4},{"tick":start+11,"angle":-37}]
        tracks[chain[1]]=[{"tick":start,"angle":-36},{"tick":start+6,"angle":-72},{"tick":start+11,"angle":-18}]
        orientation[chain[-1]]=[{"tick":0,"order":2 if i==0 else 0},
                               {"tick":12,"order":0 if i==0 else 2}]
    save("lino-walk.rig.json",{"version":1,"family":"biped",
                              "assets":{"body":"lino-walk-body.json","leg":"lino-leg.json","shoe":"lino-shoe.json"},
                              "bones":bones,"parts":parts,"anchors":anchors,
                              "clips":{"walk":{"ticks":24,"loop":True,"parts":orientation,"bones":tracks,"contacts":contacts}}})
    save("lino-walk.review.json",{"version":1,"rig":"lino-walk.rig.json","clip":"walk","palette":PALETTE,
                                  "views":{face:"lino-"+face+".json" for face in ("front","side","back")},
                                  "origin":[156,119],"travel":[20,0],
                                  "marks":["Orelhas separadas preservam a silhueta durante o balanço","Pés alternam a janela de apoio"],
                                  "contacts":[{"anchor":s,"from":12*i,"until":12*i+11,"tolerance":1}
                                              for i,s in enumerate(("near","far"))]})

def interface():
    # References live under the manifest root. The generated panels have custom hand-sized corners.
    for name,color,edge in (("paper",(238,218,164,255),(111,81,55,255)),
                            ("tea",(237,235,177,255),(66,109,85,255)),
                            ("glaze",(251,197,119,255),(135,68,50,255))):
        import zlib
        def pack(kind,payload):
            return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload))
        pixels=[]
        for y in range(11):
            row=bytearray([0])
            for x in range(11):
                corner=(x in (0,10) and y in (0,10))
                tone=(0,0,0,0) if corner else edge if x in (0,10) or y in (0,10) else color
                if (x,y) in [(2,2),(2,8),(8,2),(8,8)]:
                    tone=edge
                row.extend(tone)
            pixels.append(row)
        png=(b"\x89PNG\r\n\x1a\n"+pack(b"IHDR",struct.pack(">IIBBBBB",11,11,8,6,0,0,0))
             +pack(b"IDAT",zlib.compress(b"".join(pixels)))+pack(b"IEND",b""))
        (OUT/(name+".png")).write_bytes(png)
    save("courier.interface.json",{
        "version":1,"font":"letras.font.json","safe_area":[6,5,6,5],
        "colors":{"ink":"#352a1d","lead":"#7a3729"},
        "skins":{n:{"file":n+".png","border":[3,3,3,3]} for n in ("paper","tea","glaze")},
        "images":{"front":"courier-front.png","alt":"courier-side.png"},
        "views":{
            "menu":[
                {"id":"paper","kind":"panel","skin":"paper","x":"center","y":"center","at":[0,0],"size":[148,100]},
                {"id":"heading","kind":"text","text":"Ofícios da Margem","color":"lead","x":"center","y":"center","at":[0,-34],
                 "size":[128,16],"align":"center"},
                *[widget for index,(a,t) in enumerate((("start","Começar"),("continue","Continuar"))) for widget in [
                    {"id":a,"action":a,"kind":"panel","skin":"paper","x":"center","y":"center","at":[0,-3+index*24],"size":[108,21],
                     "states":{"hover":{"skin":"tea"},"focus":{"skin":"tea"},"confirm":{"skin":"glaze"}}},
                    {"id":a+"-label","kind":"text","text":t,"color":"ink","x":"center","y":"center",
                     "at":[0,-3+index*24],"size":[99,8],"align":"center"}]],
            ],
            "dialogue":[
                {"id":"panel","kind":"panel","skin":"paper","x":"center","y":"end","at":[0,-2],"size":[220,51]},
                {"id":"portrait","kind":"image","image":"front","frames":["front","alt"],"x":"center","y":"end","at":[-84,-8],"size":[38,36]},
                {"id":"speaker","kind":"text","bind":"speaker","color":"lead","x":"center","y":"end","at":[20,-30],"size":[160,18],"lines":2},
                {"id":"line","kind":"text","bind":"story","color":"ink","x":"center","y":"end","at":[20,-9],"size":[160,19],"lines":2,"reveal":True},
            ],
        },
    })
    # Write RGBA portraits directly from the indexed matrices used by the actual rig.
    import zlib
    for view in ("front","side"):
        matrix=rabbit(view)
        rows=[]
        for row in matrix.rows:
            rgba=bytearray([0])
            for cell in row:
                rgba.extend(bytes.fromhex(PALETTE[ABC.index(cell)][1:]+"ff") if cell!="." else b"\0"*4)
            rows.append(rgba)
        png=(b"\x89PNG\r\n\x1a\n"+pack(b"IHDR",struct.pack(">IIBBBBB",matrix.w,matrix.h,8,6,0,0,0))
             +pack(b"IDAT",zlib.compress(b"".join(rows)))+pack(b"IEND",b""))
        (OUT/("courier-"+view+".png")).write_bytes(png)


def gates():
    provenance={"author":"Pixel Engine contributors","origin":"fixture original Offícios da Margem",
                "license":"LicenseRef-Project-Owned","source":"tools/workshop_fixture.py","reviewed_by":"Codex"}
    for i,(base,ref) in enumerate((("kiln","jars"),("mill","net"),("kiln","net"))):
        original=json.loads((OUT/(base+".json")).read_text())
        tile=original["cels"]["ink"]
        g=Grid(128,96)
        for y,row in enumerate(tile):
            for x,letter in enumerate(row):
                if letter!="." and not (i==2 and x>66 and y<39):
                    g.put(x+(0 if i!=2 else 12),y,letter)
        asset=json.loads((OUT/(ref+".json")).read_text())
        for y,row in enumerate(asset["cels"]["ink"]):
            for x,c in enumerate(row):
                if c!=".":
                    g.put(x+(91 if i!=2 else 0),y+70,c)
        if i==2:
            g.poly([(16,35),(42,5),(62,35),(52,42),(16,42)],"H")
            g.rect(5,42,13,42,"9")
        cel("proposal-"+str(i+1),g)
    save("direction.review.json",{
        "version":1,"minimum_distance":.07,
        "brief":{"audience":"Jogadores de exploração acolhedora","intent":"Dois ofícios ligados pelo mesmo rio",
                 "reference_notes":"Hierarquia de massas, materiais legíveis e circulação sem texto."},
        "variants":[
            {"id":str(i+1),"image":f"proposal-{i+1}.json","provenance":provenance,"decisions":decisions}
            for i,decisions in enumerate((
                ["Telhado comprido em arco de circulação","Jarras coladas à parede quente"],
                ["Empena alta com roda saliente","Suporte de redes na margem"],
                ["Oficina em dois corpos escalonados","Poste estreito à esquerda marca a entrada"],
            ))
        ],
    })
    g=Grid(24,24)
    g.poly([(2,20),(4,13),(12,3),(20,13),(22,20)],"G")
    g.poly([(4,14),(12,6),(20,14)],"J")
    g.rect(6,14,12,6,"B")
    g.rect(10,15,4,5,"8")
    g.rect(3,20,18,1,"P")
    g.rect(5,22,14,1,"R")
    cel("mark-24",g,kind="logo")
    save("brand.json",{"version":1,"logo":"proposal-1.json","small":"mark-24.json",
                       "icons":{"house":"mark-24.json"},"light":"#f3d397","dark":"#1e2824",
                       "cover":{"image":"kiln-ground.json","at":[99,15]}})

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    building("kiln", False)
    building("mill", True)
    trees()
    props()
    scene("kiln", True)
    scene("mill")
    cast()
    walk()
    interface()
    gates()
    kiln=json.loads((OUT/"kiln.scene.json").read_text())
    kiln["dialogue_ui"]={"interface":"courier.interface.json","view":"dialogue"}
    kiln["dialogue"]=[{"tick":3,"until":20,"speaker":"Nina da Oficina da Margem",
                       "text":"O barro secou. Pode levar as três jarras.",
                       "reveal":2,"controls":[{"tick":7,"action":"pause"},{"tick":11,"action":"resume"},
                                               {"tick":16,"action":"skip"}]}]
    save("kiln.scene.json",kiln)
    rng = random.Random(6)
    value = 0
    with wave.open(str(OUT/"bank-loop.wav"), "wb") as audio:
        audio.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        pcm = []
        for j in range(48000):
            value = .978*value + .022*rng.uniform(-1., 1.)
            pcm.append(int(15000*value + 400*math.sin(j*.015)))
        audio.writeframes(struct.pack("<"+"h"*len(pcm), *pcm))
    save("trade.json",{"wave":"triangle","freq_start":391,"freq_end":660,"attack":0.024,"decay":0.08})
    for name in ("letras.font.json","letras.png"):
        shutil.copyfile(ROOT/"games/lume/assets"/name,OUT/name)


if __name__ == "__main__":
    main()
