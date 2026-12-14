#!/usr/bin/env python3
"""Build and verify an offline Oficina test APK using SDK Build Tools, no Gradle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

from export_game import android_files, read_game

ANDROID = "{http://schemas.android.com/apk/res/android}"
SDK_VERSION = "35"
BUILD_TOOLS_VERSION = "35.0.0"
ALIAS = "oficina-test"


def run(*argv, env=None):
    result = subprocess.run([str(x) for x in argv], env=env,
                            text=True, capture_output=True, timeout=150)
    if result.returncode:
        raise ValueError(f"{Path(argv[0]).name} falhou: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def unique_output(src, dest):
    # Copy in the destination directory, then atomically publish without replacement.
    with tempfile.NamedTemporaryFile(dir=dest.resolve().parent) as tmp:
        with src.open("rb") as stream:
            shutil.copyfileobj(stream, tmp)
        tmp.flush()
        os.link(tmp.name, dest.absolute())


def build(args):
    if args.out.exists():
        raise ValueError("O APK de destino já existe; escolha um novo arquivo.")
    av = args.sdk / "platforms" / f"android-{SDK_VERSION}" / "android.jar"
    bt = args.sdk / "build-tools" / BUILD_TOOLS_VERSION
    commands = {n: bt / n for n in ("aapt2", "d8", "zipalign", "apksigner")}
    if not av.is_file() or any(not p.is_file() for p in commands.values()):
        raise ValueError("Instale a plataforma Android 35 e Build Tools 35.0.0 em --sdk.")
    if args.ecj and not args.ecj.is_file():
        raise ValueError("JAR do compilador Eclipse (ECJ) não encontrado.")
    title, entry, game = read_game(args.manifest, args.project.resolve())
    files = android_files(title, entry, game, b"", args.app_id)
    with tempfile.TemporaryDirectory(prefix="oficina-apk-") as tmp:
        d = Path(tmp)
        src = d / "app/src/main"
        for key, val in files.items():
            if key.startswith("app/src/main/"):
                path = d / key
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(val)
        manifest = src / "AndroidManifest.xml"
        doc = ET.parse(manifest)
        doc.getroot().set("package", args.app_id)
        ET.register_namespace("android", ANDROID.strip("{}"))
        doc.write(manifest, encoding="utf-8", xml_declaration=True)
        resources, unsigned, aligned, signed = [d / p for p in ("res.zip","base.apk","aligned.apk","signed.apk")]
        classes, dex = d / "classes", d / "dex"
        classes.mkdir()
        dex.mkdir()
        run(commands["aapt2"], "compile", "--dir", src / "res", "-o", resources)
        run(commands["aapt2"], "link", "--manifest", manifest, "-I", av,
            "--min-sdk-version", "23", "--target-sdk-version", SDK_VERSION,
            "--version-code", "1", "--version-name", "1.0", "-A", src / "assets", "-o", unsigned, resources)
        java = sorted((src / "java").rglob("*.java"))
        if not java:
            raise ValueError("Projeto sem fontes Java.")
        if args.ecj:
            run("java", "-jar", args.ecj, "-source", "8", "-target", "8",
                "-proc:none", "-classpath", av, "-d", classes, *java)
        else:
            run("javac", "-source", "8", "-target", "8", "-proc:none",
                "-classpath", av, "-d", classes, *java)
        run(commands["d8"], "--min-api", "23", "--lib", av,
            "--output", dex, *sorted(classes.rglob("*.class")))
        with zipfile.ZipFile(unsigned,"a",compression=zipfile.ZIP_DEFLATED) as apk:
            for path in sorted(dex.glob("*.dex")):
                apk.write(path,path.name)
        run(commands["zipalign"], "-p", "-f", "4", unsigned, aligned)
        key = d / "ephemeral.p12"
        ev = {**os.environ, "OFICINA_DEV_PASS": secrets.token_urlsafe(24)}
        run("keytool", "-genkeypair", "-storetype", "PKCS12", "-keystore", key,
            "-storepass:env", "OFICINA_DEV_PASS", "-alias", ALIAS, "-keyalg", "RSA",
            "-keysize", "2048", "-validity", "365", "-dname", "CN=Oficina Teste Local", env=ev)
        run(commands["apksigner"], "sign", "--ks", key, "--ks-key-alias", ALIAS,
            "--ks-pass", "env:OFICINA_DEV_PASS", "--out", signed, aligned, env=ev)
        run(commands["zipalign"], "-c", "-p", "4", signed)
        signatures = run(commands["apksigner"], "verify", "--verbose", "--print-certs", signed)
        if "Verified using v2 scheme (APK Signature Scheme v2): true" not in signatures:
            raise ValueError("Assinatura v2 não confirmada.")
        badging = run(commands["aapt2"], "dump", "badging", signed)
        if f"package: name='{args.app_id}'" not in badging or "android.permission.INTERNET" in badging:
            raise ValueError("Pacote Android ou permissões inesperadas.")
        with zipfile.ZipFile(signed) as z:
            if not z.read("classes.dex").startswith(b"dex\n") or any(z.read("assets/game/"+k) != v for k,v in game.items()):
                raise ValueError("APK não preserva o conteúdo do jogo.")
        unique_output(signed, args.out)
        print(json.dumps({"target":"android-test-apk","test_key":"ephemeral",
            "package":args.app_id,"entry":entry,"min_sdk":23,"target_sdk":35,"signed_v2":True,
            "device_tested":False,"internet_permission":False,"asset_files_verified":len(game),
            "bytes":args.out.stat().st_size,"sha256":hashlib.file_digest(args.out.open("rb"),"sha256").hexdigest(),
            "file":str(args.out)},ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("--manifest",required=True,type=Path)
    p.add_argument("--sdk",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--ecj",type=Path,help="JAR do compilador Eclipse caso javac não esteja disponível")
    p.add_argument("--app-id",default="br.oficina.teste")
    try:
        build(p.parse_args())
    except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as e:
        p.exit(1,f"build-android-test: {e}\n")

if __name__=="__main__":
    main()
