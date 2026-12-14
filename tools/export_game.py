#!/usr/bin/env python3
"""Package a declared offline game for Web and/or as an Android Studio project."""
import argparse
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from urllib.parse import urlsplit
from xml.sax.saxutils import escape
import zipfile

MAX_TOTAL = 64 * 1024 * 1024
MAX_SPEC = 128 * 1024
PART = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}\Z")
APP = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,5}\Z")
ZIPSTAMP = (2020,1,1,0,0,0)
TEMPLATE = Path(__file__).with_name("game_export_android")/"MainActivity.java.in"

def path_name(value):
    if (not isinstance(value,str) or len(value)>240
            or not all(PART.fullmatch(x) for x in value.split("/"))
            or any(x.endswith(".") for x in value.split("/"))):
        raise ValueError(f"Caminho inválido: {value!r}")
    return value

def sha(data):
    return hashlib.sha256(data).hexdigest()

def html_refs(data):
    class Scan(HTMLParser):
        def __init__(self):
            super().__init__(); self.refs=[]
        def handle_starttag(self,tag,attrs):
            args=dict(attrs); key="src" if tag in {"script","img","audio","video","source","track","iframe"} else (
                "href" if tag=="link" and args.get("rel","").lower() in {"stylesheet","modulepreload","preload","icon","manifest"} else "")
            if key and args.get(key): self.refs.append(args[key])
            if tag=="base": raise ValueError("Não use a tag <base> em um jogo exportável.")
    parser=Scan();parser.feed(data.decode("utf-8"));return parser.refs

def local_ref(url, page):
    part=urlsplit(url)
    if part.scheme=="data": return None
    if part.scheme or part.netloc:
        raise ValueError(f"Referência de rede no HTML: {url}")
    if not part.path: return None
    paths=[] if part.path.startswith("/") else page.split("/")[:-1]
    for seg in part.path.strip("/").split("/"):
        if seg==".": continue
        if seg=="..":
            if not paths: raise ValueError("Referência sai da raiz do jogo")
            paths.pop()
        else: paths.append(seg)
    return path_name("/".join(paths))

def read_game(spec_path, project):
    if not spec_path.is_file() or spec_path.stat().st_size>MAX_SPEC: raise ValueError("Manifesto ausente ou maior que 128 KiB")
    manifest=json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(manifest,dict) or type(manifest.get("version")) is not int or manifest["version"]!=1:
        raise ValueError("Formato de manifesto esperado: version 1")
    entry=path_name(manifest["entry"]); names=manifest["files"]; title=manifest["title"]
    if not isinstance(title,str) or not title.strip() or len(title)>80 or any(ord(c)<32 for c in title):
        raise ValueError("Título inválido")
    if not isinstance(names,list) or not 1<=len(names)<=1024:
        raise ValueError("Liste de 1 a 1024 arquivos")
    out={}; fold=set(); total=0
    for i in names:
        name=path_name(i)
        if name.casefold() in fold or name in {"oficina-game.json","ABRIR.txt"}:
            raise ValueError(f"Caminho duplicado ou reservado: {name}")
        fold.add(name.casefold())
        f=project/name
        if f.resolve()!=f or not f.is_file():
            raise ValueError(f"Arquivo ausente ou caminho indireto: {name}")
        size=f.stat().st_size; total+=size
        if total>MAX_TOTAL: raise ValueError("O jogo não pode exceder 64 MiB de conteúdo")
        out[name]=f.read_bytes()
        if len(out[name])!=size: raise ValueError(f"Arquivo mudou durante a exportação: {name}")
    if entry not in out or not entry.lower().endswith(".html"):
        raise ValueError("O ponto de entrada deve ser um HTML declarado em files")
    for page,data in out.items():
        if page.lower().endswith(".html"):
            for raw in html_refs(data):
                ref=local_ref(raw,page)
                if ref is not None and ref not in out: raise ValueError(f"{page} depende de {ref}, não declarado no manifesto")
    return title,entry,out

def zip_files(files, dest):
    data=io.BytesIO()
    with zipfile.ZipFile(data,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,value in sorted(files.items()):
            item=zipfile.ZipInfo(name,ZIPSTAMP)
            item.create_system=3;item.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(item,value,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    dest=dest.absolute()
    with tempfile.NamedTemporaryFile(dir=dest.parent) as tmp:
        tmp.write(data.getbuffer());tmp.flush();os.link(tmp.name,dest)
    return data.getbuffer()

def android_files(title, entry, game, metadata, appid):
    if not isinstance(appid,str) or not APP.fullmatch(appid) or len(appid)>100:
        raise ValueError("ID Android esperado, por exemplo br.oficina.meujogo")
    if any(part in JAVA_RESERVED for part in appid.split(".")):
        raise ValueError("ID Android contém palavra reservada")
    # Use a string resource. Escape Android resource control words separately from XML.
    android_label=escape(title.replace("\\","\\\\").replace('"','\\"').replace("'","\\'"))
    fs={
        "settings.gradle":"""pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS); repositories { google(); mavenCentral() } }
rootProject.name = 'OficinaGame'
include ':app'
""",
        "build.gradle":"plugins { id 'com.android.application' version '8.7.3' apply false }\n",
        "app/build.gradle":f"""plugins {{ id 'com.android.application' }}
android {{
    namespace '{appid}'
    compileSdk 35
    defaultConfig {{
        applicationId '{appid}'
        minSdk 23
        targetSdk 35
        versionCode 1
        versionName '1.0'
    }}
}}
""",
        "app/src/main/AndroidManifest.xml":"""<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
 <application android:label="@string/game_name" android:allowBackup="false" android:usesCleartextTraffic="false"
     android:theme="@android:style/Theme.Material.NoActionBar">
  <activity android:name=".MainActivity" android:exported="true">
   <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
  </activity>
 </application>
</manifest>
""",
        "app/src/main/res/values/strings.xml":f'<resources><string name="game_name">"{android_label}"</string></resources>\n',
        f"app/src/main/java/{appid.replace('.','/')}/MainActivity.java":TEMPLATE.read_text().replace("@PACKAGE@",appid).replace("@ENTRY@",entry),
        "ABRIR.txt":"""Abra esta pasta no Android Studio. Para compilar, use SDK Android 35 + JDK 17 + Gradle 8.9 e execute gradle assembleDebug.
O pacote contém fontes, não contém um APK, chave de produção ou Gradle Wrapper.
Use somente jogos locais de sua confiança. O WebView não tem permissão de Internet.
"""
    }
    out={name:data.encode("utf-8") for name,data in fs.items()}
    out.update({"app/src/main/assets/game/"+n:data for n,data in game.items()})
    out["oficina-game.json"]=metadata
    return out

JAVA_RESERVED=set("abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for goto if implements import instanceof int interface long native new package private protected public return short static strictfp super switch synchronized this throw throws transient try void volatile while true false null _".split())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target",choices=["web","android-project"])
    parser.add_argument("project",type=Path)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--app-id",default="br.oficina.jogo")
    a=parser.parse_args()
    try:
        title,entry,game=read_game(a.manifest,a.project.resolve())
        inventory={"version":1,"target":a.target,"title":title,"entry":entry,
                   "files":{k:sha(v) for k,v in sorted(game.items())}}
        meta=(json.dumps(inventory,ensure_ascii=False,indent=2)+"\n").encode()
        if a.target=="web":
            files={**game,"oficina-game.json":meta,"ABRIR.txt":f"Extraia o ZIP. Abra {entry} num servidor HTTP estático. Se o jogo é um HTML autocontido, também pode abri-lo diretamente.\n".encode()}
        else:
            files=android_files(title,entry,game,meta,a.app_id)
        data=zip_files(files,a.out)
        print(json.dumps({"target":a.target,"file":str(a.out),"bytes":len(data),"sha256":sha(data),"entry":entry},ensure_ascii=False))
    except (OSError,KeyError,ValueError,TypeError) as e:
        print(f"export-game: {e}",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
