#!/usr/bin/env python3
"""Generate deterministic command references from the running local interfaces."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "mossrail"
OUT = ROOT / "docs/generated"
MAX_DOC = 4 * 1024 * 1024
SUB_COMMANDS = re.compile(r"^positional arguments:\n  \{([a-z][a-z0-9-]*(?:,[a-z][a-z0-9-]*)*)\}", re.M)
OPTIONS = re.compile(r"^  (-[\w-]+(?:, -[\w-]+)*)\b", re.M)
NATIVE = ("asset", "scene", "trailer", "review", "workshop", "navigation", "physics-query",
          "mesh", "timeline", "pose3d", "scene-graph", "ecs",
          "scene-visual", "localization", "runtime-check", "kernel", "game", "gameplay-framework", "animation-2d")


class ReferenceError(ValueError):
    pass


def need(condition, detail):
    if not condition:
        raise ReferenceError(detail)


def output(command, payload=None, cap=MAX_DOC, timeout=12):
    wire = b""
    if payload is not None:
        wire = b"".join((json.dumps(item, ensure_ascii=True, separators=(",", ":"))+"\n").encode("ascii")
                        for item in payload)
    env = dict(os.environ, COLUMNS="96", TERM="dumb", LC_ALL="C", PYTHONUTF8="1",
               PYTHON_COLORS="0", NO_COLOR="1")
    p = subprocess.run([str(arg) for arg in command], cwd=ROOT, env=env,
                       input=wire, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout, check=False)
    need(p.returncode == 0, "Falha na interface local: " + " ".join(map(str, command[:6]))
         + ": " + p.stderr.decode("utf-8", "replace")[:340])
    need(not p.stderr and len(p.stdout) <= cap, "Saída inesperada na interface local.")
    return p.stdout.decode("utf-8")


def children(help_text):
    match = SUB_COMMANDS.search(help_text)
    return match[1].split(",") if match else []


def cli_help():
    # One clean process, same real argument parser and formatting as ./mossrail.
    # Avoid starting Python separately for every path in the discovery tree.
    return json.loads(output((sys.executable, Path(__file__), "--help-tree-worker"), timeout=45))


def help_tree():
    from mossrail_agent import parse
    seen = set()
    entries = []

    def visit(parts):
        need(parts not in seen and len(entries) < 256 and len(parts) <= 6, "Árvore da CLI excede os limites.")
        seen.add(parts)
        captured, errors = io.StringIO(), io.StringIO()
        status = None
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(errors):
            try:
                parse([*parts, "--help"])
            except SystemExit as exc:
                status = exc.code
        need(status == 0 and not errors.getvalue(), "A ajuda do parser local falhou.")
        help_text = captured.getvalue().replace("\r\n", "\n").strip()
        help_text = help_text.replace("\noptional arguments:\n", "\noptions:\n")
        need(help_text.startswith("usage: mossrail"), "A CLI não devolveu a ajuda esperada.")
        kids = children(help_text)
        usage = re.split(r"\n\s*\n", help_text, maxsplit=1)[0]
        entries.append({"path": list(parts), "usage": usage.removeprefix("usage: "),
                        "options": [option for group in OPTIONS.findall(help_text) for option in group.split(", ")],
                        "subcommands": kids, "help": help_text})
        for child in kids:
            visit((*parts, child))

    visit(())
    return entries


def native_help(engine):
    return [{"path": list(parts), "help": output((engine, *parts, "--help")).strip()}
            for parts in ((), *((name,) for name in NATIVE))]


def request(id, method, params=None):
    item = {"jsonrpc":"2.0","method":method}
    if id is not None:
        item["id"] = id
    if params is not None:
        item["params"] = params
    return item


def replies(caller, queries):
    result = {}
    for line in output(caller, queries).splitlines():
        data = json.loads(line)
        need(type(data) is dict and "result" in data and type(data.get("id")) is int and data["id"] not in result,
             "Negociação stdio falhou ou repetiu um ID.")
        result[data["id"]] = data["result"]
    need(result.keys() == {q["id"] for q in queries if "id" in q}, "Faltam respostas stdio.")
    return result


def transports(cap):
    protocol_version = next((x.removeprefix("mcp-stdio-") for x in cap["transport"]
                             if x.startswith("mcp-stdio-")), None)
    need(protocol_version, "Capabilities não anuncia versão MCP.")
    result = {}
    with tempfile.TemporaryDirectory(prefix="mossrail-reference-") as work:
        command = (CLI, "--workspace", work)
        for name, write in (("read_only", False), ("opt_in_write", True)):
            args = ("--allow-write",) if write else ()
            rpc = replies((*command, "rpc", *args), [request(1, "mossrail.capabilities")])[1]
            need(rpc == {**cap, "session_write_enabled": write}, "Capabilities de CLI e RPC divergem.")
            queries = [
                request(1,"initialize",{"protocolVersion":protocol_version,
                         "clientInfo":{"name":"mossrail-reference","version":"1"},"capabilities":{}}),
                request(None,"notifications/initialized"),
                request(2,"tools/list"),
                request(3,"tools/call",{"name":"mossrail_capabilities","arguments":{}}),
            ]
            mcp = replies((*command, "mcp", *args), queries)
            need(mcp[1].get("protocolVersion") == protocol_version and
                 mcp[3].get("isError") is False and mcp[3].get("structuredContent") == rpc,
                 "MCP e JSON-RPC divergem em versão ou capacidades.")
            tools = mcp[2].get("tools")
            need(type(tools) is list and 1 <= len(tools) <= 128, "MCP não devolveu uma lista de ferramentas limitada.")
            named = {row["name"]: row for row in tools}
            expected = {key.replace(".","_") for key in rpc["methods"]}
            if not write:
                expected -= {"scene_apply","scene_revert"}
                expected.add("scene_plan")
            need(set(named) == expected and len(named) == len(tools), "Lista MCP não corresponde aos métodos descobertos.")
            result[name] = {"initialize":mcp[1],"rpc":rpc,"tools":tools}
    return result


def heading(parts, executable):
    return executable+(" "+" ".join(parts) if parts else "")


def fence(text):
    ticks = max((len(x) for x in re.findall(r"`+", text)), default=0)
    border = "`" * max(3, ticks+1)
    return border+"text\n"+text+"\n"+border+"\n"


def cap_index(rows):
    lines = ["| Módulo | Entrada declarada | Guia |","| --- | --- | --- |"]
    for name, item in sorted(rows.items()):
        target = posixpath.relpath(item["docs"], "docs/generated")
        entrypoint = item["entrypoint"].replace("|", "\\|")
        lines.append(f"| `{name}` | `{entrypoint}` | [documentação]({target}) |")
    return "\n".join(lines)+"\n"


def cli_markdown(doc):
    parts = ["# Referência executável das CLIs\n",
             "Gerada localmente a partir da ajuda real e da descoberta da Mossrail. "
             "Somente interfaces que existem nessa revisão são listadas. "
             "O catálogo do C++ inclui a ajuda global e os grupos que expõem ajuda própria.\n",
             "[Formato JSON](CLI-REFERENCE.json) · [Como regenerar](../GERAR-REFERENCIA-AGENTES.md)\n",
             "## CLI de agentes\n"]
    for row in doc["agent"]:
        cmd = heading(row["path"],"./mossrail")
        parts.extend((f"### `{cmd}`\n",f"Ajuda executável: `{cmd} --help`.\n",fence(row["help"])))
    parts.append("## CLI nativa\n")
    parts.extend(("### Sintaxe anunciada nas ajudas nativas\n",
                  "As linhas abaixo são invocações documentadas pelo executável, não novos comandos de ajuda. "
                  "Nem toda invocação nativa expõe `--help` próprio. As entradas de ajuda verificadas vêm a seguir.\n",
                  fence("\n".join(doc["native_invocations"]))))
    for row in doc["native"]:
        cmd = heading(row["path"],"./build/engine")
        parts.extend((f"### `{cmd}`\n",f"Ajuda executável: `{cmd} --help`.\n",fence(row["help"])))
    parts.extend(("## Módulos anunciados por descoberta\n",
                  "As entradas são dados da saída de `./mossrail capabilities`, não comandos executados para gerar a referência.\n",
                  cap_index(doc["modules"])))
    return "\n".join(parts)


def rpc_markdown(doc):
    ro, rw = doc["sessions"]["read_only"], doc["sessions"]["opt_in_write"]
    rpc = ro["rpc"]
    lines = [
        "# Referência executável JSON-RPC e MCP\n",
        "Gerada dos servidores locais reais sobre stdio. Só documenta métodos e ferramentas implementados nesta revisão. "
        "Não usa rede nem chama ações mutáveis para gerar esta página.\n",
        "[Esquemas completos em JSON](RPC-MCP-REFERENCE.json) · [Como regenerar](../GERAR-REFERENCIA-AGENTES.md)\n",
        f"JSON-RPC 2.0, protocolo Mossrail {rpc['protocol']}: no máximo {rpc['max_rpc_bytes']} bytes por mensagem e "
        f"{rpc['max_rpc_batch']} pedidos em lote. O MCP negocia `{ro['initialize']['protocolVersion']}`.\n",
        "## JSON-RPC\n",
        "`./mossrail --workspace PROJETO rpc` inicia em leitura. "
        "Para autorizar escrita local nesses métodos, o operador deve acrescentar `--allow-write`. "
        "`scene.apply` em dry-run é não mutável. Veja [revisão, erros e efeitos](../AGENT-SURFACE.md).\n",
        "| Método | Efeito anunciado | Obrigatórios | Aceitos |",
        "| --- | --- | --- | --- |",
    ]
    fmt = lambda seq: ", ".join(f"`{value}`" for value in seq) or "nenhum"
    for method, meta in sorted(rpc["methods"].items()):
        lines.append(f"| `{method}` | `{meta['effect']}` | {fmt(meta['required'])} | {fmt(meta['parameters'])} |")
    lines.extend(("\n## MCP\n",
                  "`./mossrail --workspace PROJETO mcp` anuncia a superfície somente leitura; "
                  "`mcp --allow-write` anuncia a superfície de escrita autorizada. "
                  "Execute `initialize`, depois `notifications/initialized` e `tools/list`.\n"))
    for label, session in (("Somente leitura",ro),("Escrita opt-in",rw)):
        lines.extend((f"### {label}\n","| Ferramenta | Somente leitura | Descrição |",
                      "| --- | --- | --- |"))
        for tool in session["tools"]:
            desc=tool["description"].replace("|","\\|").replace("\n"," ")
            read="sim" if tool["annotations"]["readOnlyHint"] else "não"
            lines.append(f"| `{tool['name']}` | {read} | {desc} |")
        lines.append("")
    return "\n".join(lines)+"\n"


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)+"\n").encode("utf-8")


def generate(engine):
    cap = json.loads(output((CLI, "capabilities")))
    sessions = transports(cap)
    native = native_help(engine)
    invocations = list(dict.fromkeys(
        invocation for row in native for invocation in re.findall(r"^ {0,2}(engine [^\n]+)$", row["help"], re.M)
    ))
    need(invocations, "A ajuda global nativa não devolveu linhas de invocação.")
    command = {"schema":"mossrail.agent-cli-reference/v1","scope":"implemented-and-discovered",
               "agent":cli_help(),"native":native,"native_invocations":invocations,"modules":cap["modules"]}
    rpc = {"schema":"mossrail.agent-rpc-mcp-reference/v1","scope":"implemented-and-discovered","sessions":sessions}
    return {"CLI-REFERENCE.md":cli_markdown(command).encode("utf-8"),"CLI-REFERENCE.json":encoded(command),
            "RPC-MCP-REFERENCE.md":rpc_markdown(rpc).encode("utf-8"),"RPC-MCP-REFERENCE.json":encoded(rpc)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--engine", type=Path, default=ROOT/"build/engine")
    p.add_argument("--check", action="store_true", help="reject missing or stale artifacts, without writing")
    args = p.parse_args(argv)
    try:
        rendered = generate(args.engine.absolute())
        if args.check:
            differences = [item for item, contents in rendered.items()
                           if not (args.out/item).is_file() or (args.out/item).read_bytes() != contents]
            print(json.dumps({"ok":not differences,"different":sorted(differences)}, sort_keys=True))
            return int(bool(differences))
        args.out.mkdir(parents=True, exist_ok=True)
        for name, contents in rendered.items():
            with tempfile.NamedTemporaryFile(dir=args.out,prefix=".reference-",delete=False) as opened:
                temp = Path(opened.name)
                try:
                    opened.write(contents)
                    opened.flush()
                    os.fchmod(opened.fileno(),0o644)
                    os.replace(temp,args.out/name)
                finally:
                    temp.unlink(missing_ok=True)
        print(json.dumps({"ok":True,"generated":sorted(rendered)}, sort_keys=True))
        return 0
    except (ReferenceError, OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"ok":False,"diagnostic":{"code":"MR_REFERENCE","message":str(error)[:480]}}),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    if sys.argv[1:] == ["--help-tree-worker"]:
        print(json.dumps(help_tree(), ensure_ascii=False))
    else:
        raise SystemExit(main())
