"""Five optional deterministic 3D action template rulesets (no engine/assets dependency)."""


def require(valid, message):
    if not valid:
        raise ValueError(message)


def demo(*actions):
    return [{"action":a} for a in actions]


TEMPLATES = {
    "fps": {"name":"FPS · Câmara de pulsos", "help":["Avance à câmara de treino e desligue o orbe com pulsos.",
              "A carga gasta não volta: recarregue da reserva ou pegue o único suprimento antes de entrar.",
              "Atravesse a câmara e extraia após desativar o orbe."],
             "actions":["advance","pulse","reload","supplies","extract"],
             "native_moves":{"advance":"n"}, "demo":demo("advance","pulse","pulse","pulse","advance","extract")},
    "tps": {"name":"TPS · Sentinela da galeria", "help":["Entre na galeria, recolha-se à cobertura e mire antes do disparo de luz.",
              "Mirar expõe o personagem; disparar da cobertura o recolhe. Atravesse só após desligar a sentinela."],
             "actions":["advance","cover","aim","pulse","cross","extract"],
             "native_moves":{"advance":"n","cross":"n"}, "demo":demo("advance","cover","aim","pulse","aim","pulse","cross","extract")},
    "action-rpg": {"name":"Action RPG · Relíquia do farol", "help":["Ataques geram foco. Derrote o espírito, recolha e equipe a relíquia.",
                     "Gaste foco na técnica de relíquia para vencer o guardião. Só há uma poção."],
                    "actions":["advance","strike","loot","equip","skill","heal","exit"],
                    "native_moves":{"advance":"n"}, "demo":demo("advance","strike","strike","loot","equip","advance","skill","strike","exit")},
    "soulslike": {"name":"Soulslike · Vigia de âmbar", "help":["Poupe vigor e leia o aviso do vigia.",
                    "Esquiva ou guarda abrem uma janela; o contra-ataque forte depende dela. Esperar recupera vigor, mas não protege."],
                   "actions":["advance","strike","dodge","guard","wait","punish","exit"],
                   "native_moves":{"advance":"n"}, "demo":demo("advance","strike","dodge","punish","wait","dodge","punish","exit")},
    "survival": {"name":"Survival · Primeira noite", "help":["Busque lenha finita no acampamento, alimento no bosque e água bruta no rio.",
                   "Construa abrigo, use lenha para purificar água, hidrate-se, coma e passe a noite no abrigo."],
                  "actions":["advance","retreat","gather","forage","draw_water","build","purify","drink","eat","sleep","wait"],
                  "native_moves":{"advance":"n","retreat":"s"},
                  "demo":demo("gather","gather","advance","forage","advance","draw_water","retreat","retreat","build","purify","drink","eat","sleep")},
}


def start(slug,seed):
    require(type(slug) is str and slug in TEMPLATES and type(seed) is int and 0<=seed<=0xffffffff,
            "Unknown 3D action genre or seed outside uint32.")
    variant=(seed^(seed>>11)^(seed>>21))&1
    s={"genre":slug,"seed":seed,"tick":0,"zone":0,"status":"playing"}
    if slug=="fps":
        s.update(health=8,charge=3,reserve=2,orb=5+variant,supply=True)
    elif slug=="tps":
        s.update(health=12,sentinel=5+variant,covered=False,aimed=False)
    elif slug=="action-rpg":
        s.update(health=12,wisp=3+variant,guardian=7+variant,focus=0,relic="unclaimed",potions=1)
    elif slug=="soulslike":
        s.update(health=10,boss=8+variant,stamina=6,phase="calm")
    else:
        s.update(wood=0,wood_left=4,berries=0,berries_left=2,raw_water=0,draws_left=2,
                 clean_water=0,hunger=14,thirst=13,warmth=12-variant,shelter=False,fed=False,hydrated=False)
    return s


def fps(s,a):
    if a=="advance":
        require(s['zone']==0 or s['zone']==1 and s['orb']==0, "The active orb blocks the chamber exit.")
        s['zone']+=1
    elif a=="pulse":
        require(s['zone']==1 and s['orb']>0 and s['charge']>0, "No target or charge for the pulse.")
        s['charge']-=1
        s['orb']=max(0,s['orb']-2)
    elif a=="reload":
        amount=min(3-s['charge'],s['reserve'])
        require(amount>0,"No empty slot or reserve charge.")
        s['charge']+=amount;s['reserve']-=amount
    elif a=="supplies":
        require(s['zone']==0 and s['supply'],"The entrance supply is gone or out of reach.")
        s['supply']=False;s['reserve']+=3
    else:
        require(s['zone']==2 and not s['orb'],"The exit is locked.")
        s['status']='won'
    if s['zone']==1 and s['orb']:
        s['health']-=1


def tps(s,a):
    if a=="advance":
        require(s['zone']==0,"Only the entry path reaches the gallery.")
        s['zone']=1
    elif a=="cover":
        require(s['zone']==1 and s['sentinel'] and (not s['covered'] or s['aimed']),"Cover is already held or unavailable.")
        s['covered']=True;s['aimed']=False
    elif a=="aim":
        require(s['zone']==1 and s['sentinel'] and not s['aimed'],"No untargeted sentinel in reach.")
        s['aimed']=True
    elif a=="pulse":
        require(s['zone']==1 and s['sentinel'] and s['aimed'],"Aim before releasing a pulse.")
        s['aimed']=False;s['sentinel']=max(0,s['sentinel']-(3 if s['covered'] else 2))
    elif a=="cross":
        require(s['zone']==1 and not s['sentinel'],"The sentinel still controls the crossing.")
        s['zone']=2;s['covered']=False
    else:
        require(s['zone']==2 and not s['sentinel'],"The exit is past the gallery.")
        s['status']='won'
    if s['zone']==1 and s['sentinel'] and (not s['covered'] or s['aimed']):
        s['health']-=2


def action_rpg(s,a):
    if a=="advance":
        require(s['zone']==0 or s['zone']==1 and s['wisp']==0 and s['relic']=='equipped',
                "Equip the recovered relic before entering the guardian room.")
        s['zone']+=1
    elif a=="strike":
        enemy='wisp' if s['zone']==1 else 'guardian'
        require(s['zone'] in (1,2) and s[enemy]>0,"No foe in the active room.")
        s[enemy]=max(0,s[enemy]-(3 if s['relic']=='equipped' else 2))
        s['focus']=min(5,s['focus']+1)
    elif a=="loot":
        require(s['zone']==1 and not s['wisp'] and s['relic']=='unclaimed',"Relic cannot be collected here or twice.")
        s['relic']='carried'
    elif a=="equip":
        require(s['relic']=='carried',"Only a carried unequipped relic can be equipped.")
        s['relic']='equipped'
    elif a=="skill":
        require(s['zone']==2 and s['guardian'] and s['relic']=='equipped' and s['focus']>=2,
                "The technique needs an equipped relic, focus and a live guardian.")
        s['focus']-=2;s['guardian']=max(0,s['guardian']-5)
    elif a=="heal":
        require(s['potions']>0 and s['health']<12,"No potion or no missing life.")
        s['potions']-=1;s['health']=min(12,s['health']+4)
    else:
        require(s['zone']==2 and not s['guardian'] and s['relic']=='equipped',"Exit requires the defeated guardian and equipped relic.")
        s['status']='won'
    if (s['zone']==1 and s['wisp']) or (s['zone']==2 and s['guardian']):
        s['health']-=1


def souls(s,a):
    if a=="advance":
        require(s['zone']==0,"The duel arena was already entered.")
        s['zone']=1
        return
    if a=="exit":
        require(s['zone']==1 and not s['boss'],"The watcher must fall before the exit opens.")
        s['status']='won'
        return
    require(s['zone']==1 and s['boss']>0,"The watcher is not active.")
    phase=s['phase']
    cost={'strike':2,'dodge':1,'guard':2,'wait':0,'punish':2}[a]
    require(s['stamina']>=cost,"Insufficient stamina.")
    if a in ('dodge','guard'):
        require(phase=='tell',"Defend during the visible attack warning.")
    if a=='punish':
        require(phase=='recovery',"Counter move requires the recovery window.")
    s['stamina']-=cost
    if a=='wait':
        s['stamina']=min(6,s['stamina']+3)
    if phase=='tell':
        s['health']-=0 if a=='dodge' else 1 if a=='guard' else 3
        s['phase']='recovery'
    elif phase=='recovery':
        if a in ('strike','punish'):
            s['boss']=max(0,s['boss']-(4 if a=='punish' else 2))
        s['phase']='calm'
    else:
        if a=='strike':
            s['boss']=max(0,s['boss']-2)
        s['phase']='tell'


def survival(s,a):
    z=s['zone']
    if a=="advance":
        require(z<2,"The river is the farthest location.");s['zone']+=1
    elif a=="retreat":
        require(z>0,"Already at the camp.");s['zone']-=1
    elif a=="gather":
        require(z==0 and s['wood_left']>0,"The camp's wood is exhausted or out of reach.")
        qty=min(2,s['wood_left']);s['wood_left']-=qty;s['wood']+=qty
    elif a=="forage":
        require(z==1 and s['berries_left']>0,"The forest's berries are exhausted or out of reach.")
        s['berries_left']-=1;s['berries']+=1
    elif a=="draw_water":
        require(z==2 and s['draws_left']>0,"The river supply is exhausted or out of reach.")
        s['draws_left']-=1;s['raw_water']+=1
    elif a=="build":
        require(z==0 and not s['shelter'] and s['wood']>=3,"A new camp shelter needs three pieces of wood.")
        s['wood']-=3;s['shelter']=True
    elif a=="purify":
        require(z==0 and s['shelter'] and s['wood']>0 and s['raw_water']>0,"Purification needs shelter, wood and raw water.")
        s['wood']-=1;s['raw_water']-=1;s['clean_water']+=1
    elif a=="drink":
        require(s['clean_water']>0,"Purify water before drinking.")
        s['clean_water']-=1;s['thirst']=min(13,s['thirst']+8);s['hydrated']=True
    elif a=="eat":
        require(s['berries']>0,"No food left in inventory.")
        s['berries']-=1;s['hunger']=min(14,s['hunger']+7);s['fed']=True
    elif a=="sleep":
        require(z==0 and s['shelter'] and s['hydrated'] and s['fed'] and s['tick']>=8 and
                min(s['hunger'],s['thirst'],s['warmth'])>=2,"Wait for night at shelter after adequate food and water.")
        s['status']='won'
    s['hunger']-=1;s['thirst']-=1
    if s['tick']>=8 and (s['zone']!=0 or not s['shelter']):
        s['warmth']-=1
    if min(s['hunger'],s['thirst'],s['warmth'])<=0:
        s['status']='lost'


RULES={"fps":fps,"tps":tps,"action-rpg":action_rpg,"soulslike":souls,"survival":survival}


def step(slug,state,cmd):
    require(type(slug) is str and slug in TEMPLATES and type(state) is dict and state.get('genre')==slug and
            state.get('status')=='playing',"Unknown genre, incompatible state or finished session.")
    require(type(cmd) is dict and cmd.keys()=={'action'} and type(cmd['action']) is str and
            cmd['action'] in TEMPLATES[slug]['actions'],"Command must contain one supported action string.")
    newer=dict(state)
    newer['tick']+=1
    RULES[slug](newer,cmd['action'])
    if ('health' in newer and newer['health']<=0) or (newer['status']=='playing' and newer['tick']>=128):
        newer['status']='lost'
    return newer
