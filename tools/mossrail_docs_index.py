#!/usr/bin/env python3
"""Index the versioned offline instructions for Mossrail agents."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "docs/agent-docs.v1.json"
SCHEMA = "mossrail.agent-docs/v1"
OPERATING = ("agents", "audio", "author", "core", "game", "graphics", "navigation", "parsers", "physics")
SECTIONS = {
    "instructions": ("AGENTS.md", "llms.txt", "docs/REFERENCIA-AGENTES.md"),
    "reference": ("docs/generated/CLI-REFERENCE.md", "docs/generated/CLI-REFERENCE.json",
                  "docs/generated/RPC-MCP-REFERENCE.md", "docs/generated/RPC-MCP-REFERENCE.json",
                  "docs/GERAR-REFERENCIA-AGENTES.md"),
    "procedures": ("docs/GUIAS-AGENTES.md", "docs/SDK-AGENTES-LOCAL.md", "docs/REPLAY-WORKFLOW.md", "docs/PROJECT-KIT.md",
                   "docs/SCENE-AUTHORING-REFERENCE.md", "docs/RELEASE-READINESS.md",
                   "docs/CONTEXTO-AGENTES.md", "docs/EFICIENCIA-AGENTES.md",
                   "docs/CONTEXTO-DELTA.md", "docs/COMPACT-SCENE-QUERY.md", "docs/PROJECT-INDEX-CACHE.md", "docs/CONTEXTO-SEMANTICO.md", "docs/SEGURANCA-COLABORACAO.md",
                   "docs/MERGE-ARVORE-INTEIRA.md", "docs/MERGE-JOURNAL-LOCAL.md", "docs/ORCAMENTO-EXECUTOR-LOCAL.md",
                   "docs/FRONTEIRAS-IMPORTACAO.md", "docs/ROLLBACK-GIT-LOCAL.md",
                   "docs/APROVACAO-GIT-ASSINADA.md", "docs/METRICAS-DE-PRODUCAO.md",
                   "docs/GAME-DESIGN.md", "docs/LAB-BALANCEAMENTO.md", "docs/PIPELINE-ASSETS.md", "docs/CONTROLADORES.md", "docs/SHADERS-MATERIAIS.md", "docs/SIMULACAO-GAMEPLAY.md", "docs/PROFILER-RUNTIME.md", "docs/ARENA-COMBATE.md", "docs/PARTICULAS-VFX.md", "docs/ECS-FLUXOS.md", "docs/ANIMACAO-3D-FLUXOS.md", "docs/ILUMINACAO-3D.md", "docs/OFICINA-ARTE-INTEROP.md", "docs/MUNDOS-ABERTOS.md", "docs/INTERFACE-JOGOS.md", "docs/SISTEMA-DE-BUILD.md", "docs/COMPONENTES-REUTILIZAVEIS.md", "docs/DIRECAO-ARTISTICA.md", "docs/LEVEL-BLOCKOUT.md", "docs/VALIDACAO-GAMEPLAY.md",
                   "docs/MONITORAMENTO-AGENTES.md", "docs/GERACAO-PROCEDURAL.md",
                   "docs/CICLO-DE-PRODUCAO.md", "docs/DIAGNOSTICO-ESTRUTURADO.md",
                   "docs/FEEDBACK-VISUAL.md", "docs/IA-GAMEPLAY.md", "docs/PERFIS-VISUAIS.md", "docs/SEQUENCIADOR-CINEMATICO.md", "docs/ACESSIBILIDADE-PORTATIL.md"),
    "machine_contracts": ("docs/CONTRATOS-INTERFACE.md", "schemas/interface-catalog.v1.json", "schemas/agent-docs.v1.schema.json",
                          "docs/AGENT-OPERATIONS.v1.json", "docs/AGENT-OPERATIONS.md"),
}

def file_path(name):
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("Expected a repository-relative documentation path.")
    current = ROOT
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Symlinks not allowed in indexed resources: {name}")
    if not current.is_file():
        raise ValueError(f"Missing indexed resource: {name}")
    return current

def identity(name):
    path = file_path(name)
    if path.stat().st_size > 3 * 1024 * 1024:
        raise ValueError(f"Indexed resource too large: {name}")
    data = path.read_bytes()
    data.decode("utf-8")
    return {"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}

def index():
    d = json.loads(file_path("engine.layout.json").read_bytes())
    names = [m["namespace"] for m in d["modules"]]
    if len(names) != len(set(names)) or set(names) & set(OPERATING):
        raise ValueError("Duplicate module namespace.")
    files = {key: [identity(f) for f in values] for key, values in SECTIONS.items()}
    guides = {name: identity(f"{name}/AGENTS.md") for name in sorted([*names, *OPERATING])}
    return {
        "schema": SCHEMA,
        "revision": "BYOA 21",
        "scope": "Documented, locally executable Mossrail interfaces; the engine specification also describes future work.",
        "specification": identity("MOSSRAIL_SPECIFICATION.md"),
        "canonical_module_count": len(names),
        "operating_directory_count": len(OPERATING),
        "sections": files,
        "module_guides": guides,
    }

def data():
    return (json.dumps(index(), ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    flags = cli.add_mutually_exclusive_group()
    flags.add_argument("--check", action="store_true", help="verify that the checked-in index matches without writing")
    flags.add_argument("--write", action="store_true", help="atomically replace the owned versioned index")
    args = cli.parse_args(argv)
    try:
        raw = data()
        if args.check and file_path(INDEX.relative_to(ROOT).as_posix()).read_bytes() != raw:
            raise ValueError("Documentation index is stale; review changes and regenerate it.")
        if args.write:
            if INDEX.is_symlink():
                raise ValueError("Refusing to overwrite a symlink.")
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(dir=INDEX.parent, delete=False) as stream:
                    tmp = Path(stream.name)
                    stream.write(raw)
                tmp.chmod(0o644)
                os.replace(tmp, INDEX)
            finally:
                if tmp is not None and tmp.exists():
                    tmp.unlink()
        if not args.check and not args.write:
            print(raw.decode(), end="")
        return 0
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
