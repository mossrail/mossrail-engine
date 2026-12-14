"""Check and assemble a game's static layer with versioned Oficina runtime modules."""
import argparse, hashlib, json, re, sys
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent
def within(root, relative):
    if not isinstance(relative,str) or "\\" in relative or Path(relative).is_absolute():
        raise ValueError("expected in-project path")
    file=(root/relative).resolve()
    if not file.is_relative_to(root) or file==root: raise ValueError("path escapes project")
    return file
def sha(data):return hashlib.sha256(data).hexdigest()
class Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.local=[];self.scripts=[]
    def handle_starttag(self,tag,attrs):
        fields=dict(attrs)
        if tag=="script" and "src" in fields:self.scripts.append(fields["src"])
        url=fields.get("src") if tag in ("script","img","source","audio") else fields.get("href") if tag=="link" else None
        if url:
            parts=urlsplit(url)
            if not parts.scheme and not parts.netloc and parts.path:self.local.append(parts.path)
def run(project, spec, check):
    if spec.get("version")!=1 or not re.fullmatch(r"[a-z0-9-]{1,48}",spec["id"]):raise ValueError("unknown web bundle manifest")
    dist=(project/"dist").resolve()
    exports={}
    for folder,name in [(dist,"modules"),(project,"service")]:
        for dst,src in spec[name].items():
            target=within(folder,dst);source=within(ROOT,src)
            if source.suffix not in (".js",".mjs") or target.suffix!=source.suffix:raise ValueError("unsupported runtime resource type")
            data=source.read_bytes()
            if check:
                if not target.is_file() or target.read_bytes()!=data:raise ValueError(f"runtime resource stale: {dst}")
            else:
                temp=target.with_name(target.name+".oficina-tmp")
                temp.write_bytes(data);temp.replace(target)
            exports[dst]=sha(data)
    entries={}
    requirement=spec["require"]
    for page in spec["entrypoints"]:
        path=within(dist,page);tags=Tags();tags.feed(path.read_text())
        for link in tags.local:
            file=within(dist,link.lstrip("/"))
            if not file.is_file():raise ValueError(f"missing web asset {link} in {page}")
        for script in requirement[page]:
            if tags.scripts.count(script)!=1:raise ValueError(f"runtime resource absent or duplicated: {script} in {page}")
        entries[page]={"sha256":sha(path.read_bytes()),"scripts":tags.scripts}
    return {"id":spec["id"],"active_runtime":exports,"entrypoints":entries}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path);p.add_argument("spec",type=Path);p.add_argument("--check",action="store_true")
    args=p.parse_args()
    try:
        print(json.dumps(run(args.project.resolve(),json.loads(args.spec.read_text()),args.check),indent=2))
    except (OSError,TypeError,KeyError,ValueError) as e:
        print(str(e),file=sys.stderr);return 1
if __name__=="__main__":sys.exit(main())
