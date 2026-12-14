"""Create playable-history-derived EDLs. No artwork or gameplay is supplied by the editor."""
import argparse
import json
from pathlib import Path
import subprocess
from replay import solve, GAME


def write(file,obj):
    file.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("engine",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--mp4",action="store_true")
    args=cli.parse_args()
    engine=str(args.engine.resolve())
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    replay,trace,state=solve(engine)
    write(out/"replay.json",replay)
    write(out/"actions.json",trace)
    write(out/"result.json",state)
    ticks=[0]
    for e in replay["timeline"]: ticks.append(ticks[-1]+e["ticks"])
    def capture(id,items,setup=()):
        script=out/f"{id}.json"
        write(script,{"version":1,"setup":list(setup),"timeline":items})
        subprocess.run([engine,"game","capture","--in",str(GAME),"--replay",script,"--out",out/id],
                       check=True,stdout=subprocess.DEVNULL)
    capture("gameplay",replay["timeline"])
    capture("title",[{"ticks":144}])
    cut=next(i["index"] for i in trace if i["event"]=="finale")
    capture("ending", [{"ticks":144}],[i["action"] for i in replay["timeline"][:cut+1]]+["choice_1"])
    lit=[event["index"] for event in trace if event["event"]=="lit"]
    def shot(id,source,begin,end,caption,hook,vertical=(52,31,216,130),transition="cut",title=""):
        return {"id":id,"source":source,"in":begin,"out":end,"wide":[0,0,320,180],"vertical":list(vertical),"vertical_fit":True,
               "transition":transition,"fade_ticks":14 if transition=="crossfade" else 1,"caption":caption,
               "title":title,"hook":hook}
    cuts=[shot("spark","gameplay",ticks[lit[0]]-72,ticks[lit[0]]+47,
               "Gire os espelhos. Leve a luz ao lampião.", "Um espelho muda o trajeto do raio."),
          shot("brook","gameplay",ticks[lit[1]]-77,ticks[lit[1]]+49,
               "Atravesse o rio e reacenda o vale.", "A ponte distribui luz para a margem oposta.",transition="crossfade"),
          shot("peak","gameplay",ticks[lit[2]]-80,ticks[lit[2]]+54,
               "No Pico da Lua, a última luz aguarda.", "O quebra-cabeça final tem cinco espelhos.",transition="crossfade"),
          shot("endcard","title",0,126,"Jogue Lume e o Vale das Lanternas.", "Marca e atmosfera",vertical=(58,16,204,133),transition="crossfade")]
    teaser=[shot("night","title",8,100,"A noite da festa chegou.", "Abertura de jogo, marca e clima.",vertical=(58,16,204,133)),
            shot("turn","gameplay",ticks[lit[0]]-48,ticks[lit[0]]+39,"Uma luz mostra o caminho.", "Rotação e resultado.",transition="crossfade"),
            shot("light","ending",0,118,"Lume e o Vale das Lanternas.", "O valor da pequena luz.",vertical=(42,10,236,154),transition="crossfade")]
    for kind,shots in (("gameplay-trailer",cuts),("story-teaser",teaser)):
        edl=out/f"{kind}.edl.json"
        write(edl,{"version":1,"require_gameplay":True,"title":"Lume e o Vale das Lanternas","story":"Uma aprendiz restabelece a luz que guia os vizinhos do vale.","shots":shots})
        cmd=[engine,"trailer","render","--in",edl,"--out",out/kind]
        if args.mp4:cmd.append("--mp4")
        report=json.loads(subprocess.check_output(cmd,text=True))
        assert report["mix"]["clipped_samples"]==0
        if args.mp4:
            assert all(item["status"]=="verified" for f in report["formats"].values() for item in f["video"].values())
        print(kind,report["ticks"],report["formats"],flush=True)


if __name__=="__main__":
    main()
