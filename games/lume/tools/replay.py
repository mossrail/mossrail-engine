"""Verify every chapter and write a replay from accepted native-engine actions."""
from collections import deque
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

GAME = Path(__file__).resolve().parents[1] / "campaign.json"
DIRECTIONS = {"up": (0,-1), "right": (1,0), "down": (0,1), "left": (-1,0)}
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


def solve(engine):
    document=json.loads(GAME.read_text())
    with TemporaryDirectory() as root:
        with subprocess.Popen([engine,"game","session","--in",str(GAME),"--out",root],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as native:
            def req(payload):
                native.stdin.write(json.dumps(payload)+"\n")
                native.stdin.flush()
                answer=json.loads(native.stdout.readline())
                assert answer["ok"], answer
                return answer["state"]

            trace=[]
            timeline=[]
            state=req({})

            def action(key,ticks=6):
                nonlocal state
                state=req({"action":key,"animate":False})
                timeline.append({"action":key,"ticks":ticks})
                trace.append({"index":len(timeline)-1,"event":state["event"],"chapter":state["chapter"],"position":state["position"]})

            action("start",110)
            action("start",30)
            # Face a fixture from the selected neighbor. The blocked step sets direction.
            def travel(board, goals):
                obstacles={tuple(board[name]) for name in ("gate","lamp","target")}
                obstacles.add(tuple(board["friend"]["at"]))
                obstacles.update(tuple(item["at"]) for item in board["mirrors"])
                def legal(x,y):
                    return 0<=y<8 and 0<=x<13 and board["map"][y][x] not in "#~" and (x,y) not in obstacles
                begin=tuple(state["position"])
                queue=deque([(begin,[])])
                seen={begin}
                while queue:
                    at, path=queue.popleft()
                    if at in goals:
                        for key in path: action(key)
                        return goals[at]
                    for key,(dx,dy) in DIRECTIONS.items():
                        dest=(at[0]+dx,at[1]+dy)
                        if legal(*dest) and dest not in seen:
                            seen.add(dest)
                            queue.append((dest,path+[key]))
                raise AssertionError((state["chapter"],begin,goals))
            def interact(board,target,event,ticks=24):
                g={(target[0]-dx,target[1]-dy):key for key,(dx,dy) in DIRECTIONS.items()}
                direction=travel(board,g)
                action(direction,3)
                action("interact",ticks)
                assert state["event"]==event, state
            # Independent level-design oracle: every shipped mirror must change once.
            for i,board in enumerate(document["chapters"]):
                interact(board,board["gate"],"gate_locked",17)
                interact(board,board["friend"]["at"],"talk",73)
                for memory in board["memories"]: travel(board,{tuple(memory["at"]):None})
                assert state["memories"]==3*(i+1)
                for j,m in enumerate(board["mirrors"]):
                    interact(board,m["at"],"lit" if j+1==len(board["mirrors"]) else "turn",48 if j+1==len(board["mirrors"]) else 17)
                assert state["lit"] and state["ray"][-1]==board["target"]
                interact(board,board["gate"],"finale" if i+1==len(document["chapters"]) else "chapter",100)
                if i+1<len(document["chapters"]): action("start",30)
            assert state["mode"]=="ending"
            checkpoint=state["save"]
            action("choice_1",150)
            assert state["mode"]=="credits" and state["ending"]=="semente"
            result=req({"new":True,"restore":state["save"],"portrait":True})
            assert result==state
            other=req({"new":True,"restore":checkpoint,"action":"choice_2"})
            assert other["ending"]=="canção" and other["memories"]==state["memories"]
            return {"version":1,"timeline":timeline}, trace, state


if __name__=="__main__":
    engine=str(Path(sys.argv[1]).resolve())
    timeline,trace,state=solve(engine)
    if len(sys.argv)>2:
        out=Path(sys.argv[2])
        out.mkdir(parents=True,exist_ok=True)
        for name,data in (("replay.json",timeline),("actions.json",trace),("result.json",state)):
            (out/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
    print(f"{state['chapter']} chapters, {state['memories']} memories, {state['rotations']} rotations; both endings and portrait restore verified")
