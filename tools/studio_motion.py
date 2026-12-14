"""Optional visual proof of the native water/light passes using the local encoder."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    args=argparse.ArgumentParser()
    args.add_argument("engine",type=Path)
    args.add_argument("scene",type=Path)
    args.add_argument("output",type=Path)
    cli=args.parse_args()
    engine=str(cli.engine.resolve())
    scene=cli.scene.resolve()
    out=cli.output.resolve()
    out.mkdir()
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        def render(index):
            tick=index*5
            one=root/f"pass-{index}"
            manifest=json.loads(subprocess.check_output([engine,"scene","paint","--in",scene,"--tick",str(tick),"--out",one,"--json"],text=True))
            shutil.move(one/"scene.png",out/f"frame-{index:03}.png")
            return {"tick":tick,"passes":manifest["passes"]}
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows=list(pool.map(render,range(24)))
    result={"frames":len(rows),"fps":12,"source_fps":60,"source":scene.name,"kind":"animated_environment_study","ticks":rows,
            "mp4":"unavailable"}
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        video=out/"study.mp4"
        subprocess.run(["ffmpeg","-v","error","-n","-framerate","12","-i",out/"frame-%03d.png",
                        "-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2","-an","-c:v","libx264","-threads","2","-crf","21",
                        "-pix_fmt","yuv420p","-movflags","+faststart",video],check=True)
        report=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",video],text=True))
        stream=report["streams"][0]
        assert stream["r_frame_rate"]=="12/1" and int(stream["nb_frames"])==24 and abs(float(stream["duration"])-2)<.001
        result.update(mp4=video.name,bytes=video.stat().st_size,probe=stream)
    (out/"motion.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    main()
