#!/usr/bin/env python3
"""Build the conservative, source-linked Mossrail public compliance matrix."""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from collections import Counter

ROOT = next((p for p in Path(__file__).resolve().parents if (p / "docs/REQUIREMENTS.json").is_file()), Path(__file__).resolve().parents[1])
PATH_RE = re.compile(r"(?:^|(?<=\s))((?:tools|tests|core|game|graphics|physics|audio|templates|author|runtime|docs|exporters|navigation|parsers)/[A-Za-z0-9_.*/-]+)")
ART_CODE = "docs/MOSSRAIL_ART_INTELLIGENCE_LEDGER.json"
STUDIO_CODE = "docs/MOSS-STUDIO-DELIVERY-INDEX.json"
REQUIREMENTS = "docs/REQUIREMENTS.json"
STUDIO_LEDGER = "docs/STUDIO-GRADE-LEDGER.json"
SPEC_ART = "docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md"
SPEC_CORE = "MOSSRAIL_SPECIFICATION.md"
OMITTED = "Referências privadas e arquivos fechados de evidência (.zip) não são distribuídos nesta edição."

# The source declarations cannot move a missing receipt or a prototype to done.
# A passing fixture is also not a claim of whole-specification coverage.
SLICED = {
    78: "O adaptador prepara entrega/importação; a geração é externa, não uma capacidade própria do motor.",
    89: "A evidência não cobre o desempenho em toda a variedade de hardware ou todos os perfis de acessibilidade.",
    90: "A medição automatizada não equivale a avaliação humana de sensação de jogo.",
    96: "A fixture inclui emulação de viewport/toque; não é auditoria universal de interação e acessibilidade.",
    97: "Primeira sessão automatizada não mede abandono real ou compreensão humana.",
    107: "A integração com CI não é certificação de todos os builds/plataformas.",
    108: "Medições do ambiente histórico não são limites garantidos de outros dispositivos.",
    110: "Transporte local AF_UNIX e rollback demonstrados; sem submissão real a loja/serviço de produção.",
    113: "Comparação de dois projetos e revisão cega sem notas humanas, custo completo ou certificação externa.",
    115: "O teste depende de uma referência privada e não pode ser repetido integralmente pela árvore pública.",
    139: "A prova usa casos limitados de simulação e não implica estabilidade universal ou solver de produção.",
    140: "Backend e fixture medidos não equivalem a paridade em todos os renderizadores.",
    145: "Há evidência de importação e adulteração recusada, não de nova chamada a provedor neste teste.",
    151: "Matriz de compatibilidade/testes selecionados não prova paridade com ferramentas externas.",
    152: "Exportações das lanes verificadas não são provas de autoria independente para todo o pipeline amplo.",
    153: "Índice e gates são evidência de entrega auditada, não validação integral das 193 seções.",
    173: "Revisão independente observacional por agente; não é teste perceptual humano em movimento.",
    187: "Aprendizado limitado às referências declaradas; não valida novas fontes de origem desconhecida.",
    190: "Métricas de similaridade não demonstram originalidade jurídica ou não infração.",
    191: "Validação de declarações e origem não é verificação legal independente dos direitos.",
    193: "Piloto em Ronda Neon. Falta a arena de ilha executável com as quatro artes exatas, avaliação cega desse gameplay e benchmark completo.",
}


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def table(path):
    return {int(r[0]): r[1:] for line in (ROOT / path).read_text().splitlines() if (r := line.split("\t"))}


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def safe_present(path):
    p = Path(path)
    return not p.is_absolute() and ".." not in p.parts and (ROOT / path).is_file()


def unique(items):
    return list(dict.fromkeys(items))


def compact(x, n=540):
    x = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, separators=(", ", ": "))
    x = " ".join(x.split())
    return x if len(x) <= n else x[:n-1] + "…"


def command_rows(receipt):
    out = []
    for key in ("checks", "programs", "verification", "integrated_argv"):
        val = receipt.get(key, [])
        if key == "integrated_argv" and isinstance(val, list) and all(isinstance(v,str) for v in val):
            val = [{"argv": val}]
        if isinstance(val, dict):
            val = [val]
        if not isinstance(val, list):
            continue
        for obj in val:
            if not isinstance(obj, dict):
                continue
            cmd = obj.get("command") or obj.get("argv") or obj.get("name")
            if isinstance(cmd, list):
                cmd = " ".join(map(str, cmd))
            if cmd:
                out.append({
                    "comando_ou_log": str(cmd),
                    "saida_historica": obj.get("exit"),
                    "sha256_log": obj.get("log_sha256") or obj.get("receipt_sha256"),
                })
    return out


def mechanisms(paths):
    nodes, methods = [], []
    for path in paths:
        if not safe_present(path):
            nodes.append({"arquivo":path, "presente":False, "simbolos": []})
            continue
        content = (ROOT / path).read_text(encoding="utf-8",errors="replace")
        symbols = []
        if path.endswith(".py"):
            try:
                tree = ast.parse(content)
                if ds := ast.get_docstring(tree):
                    methods.append(compact(ds,220))
                for x in tree.body:
                    if isinstance(x,(ast.FunctionDef, ast.AsyncFunctionDef,ast.ClassDef)) and not x.name.startswith("_"):
                        symbols.append({"nome":x.name,"linha":x.lineno,"tipo":"declaracao"})
            except SyntaxError:
                pass
        elif path.endswith((".js",".mjs",".cjs",".cpp",".hpp")):
            for no,line in enumerate(content.splitlines(),1):
                match = re.match(r"^\s*(?:export\s+)?(?:(?:async\s+)?function\s+|(?:struct|class)\s+|[\w:<>\[\] ,*&]+\s+)([A-Za-z_]\w*)\s*(?:\([^;]*$|\{|:)",line)
                if match and match[1] not in ("if","for","switch","while","return","catch") and not re.match(r"\s+(if|for|return|while|switch|catch)\b",line):
                    symbols.append({"nome":match[1],"linha":no,"tipo":"indice textual (conferir declaracao)"})
        elif path.endswith(".html"):
            for no,line in enumerate(content.splitlines(),1):
                if s := re.search(r'<script[^>]+src="([^"]+)"',line):
                    symbols.append({"nome":s[1],"linha":no,"tipo":"controlador referenciado"})
        nodes.append({"arquivo":path,"presente":True,"simbolos":symbols[:14]})
    return nodes, methods


def make_test_sources(commands):
    make = (ROOT / "Makefile").read_text()
    targets = [m[1] for c in commands if (m := re.match(r"^make\s+(test[-_a-zA-Z0-9]*)",c["comando_ou_log"]))]
    files=[]
    for k in targets:
        row = re.search(r"^"+re.escape(k)+r":[^\n]*\n((?:[ \t]+[^\n]*\n|\n)*)",make,re.M)
        if row:
            files.extend(x for x in PATH_RE.findall(row[1]) if x.startswith("tests/") and safe_present(x))
    return unique(files)


def linked(paths, tests, related, commands):
    # Explicit implementation paths first. Tool argv from receipts corroborates
    # links, but test paths and documents are retained in separate columns.
    impl = list(paths)
    for c in commands:
        for match in PATH_RE.findall(c["comando_ou_log"]):
            if match.startswith("tests/") and safe_present(match):
                tests.append(match)
            elif match.startswith(("tools/","core/","game/")) and not Path(match).name.startswith(("test_","acceptance_")) and safe_present(match):
                impl.append(match)
    tests.extend(make_test_sources(commands))
    for test in unique(tests)[:4]:
        if not safe_present(test):
            continue
        src = (ROOT / test).read_text(errors="replace")
        for token in PATH_RE.findall(src):
            if token.startswith("tools/") and safe_present(token):
                related.append(token)
    return unique(impl)[:10], unique(tests), unique(related)[:12]


def extract_result(receipt):
    include = ("requirements","clauses","observed","preview","result","integrated_report","measured","proof","experiment","observations","observed_gameplay")
    out = {}
    for k in include:
        if k in receipt:
            v=receipt[k]
            if isinstance(v,list) and all(isinstance(y,dict) for y in v):
                out[k] = [{"criterio":y.get("criterion") or y.get("clause") or y.get("id") or y.get("title"), "resultado":y.get("result"), "observacao":y.get("verification") or y.get("evidence") or y.get("proof")} for y in v][:20]
            elif isinstance(v, (bool,int,float,str,list,dict)):
                out[k] = v
    scalars = {}
    for k,v in receipt.items():
        if isinstance(v,(bool,int,float)) and k not in {"section","version"}:
            scalars[k]=v
        if len(scalars)>=14:
            break
    if scalars:
        out["metricas_ou_flags_do_recibo"] = scalars
    if not out:
        recorded={}
        for k,v in receipt.items():
            if k not in {"section","status","version","schema","specification_sha256","config","request","input","source","reviewer","checks","programs"} and not re.search(r"(?i)(hash|sha256|secret|token|credential|password|email)",k):
                if isinstance(v,(dict,str,list)):
                    if len(compact(v,1001))<=1000:
                        recorded[k]=v
            if len(recorded)>=6:
                break
        if recorded:
            out["campos_do_recibo"]=recorded
    if receipt.get("section")==193:
        tasks=receipt.get("pilot",{}).get("tasks",[])
        out["piloto"]={"tarefas":len(tasks),"notas_cegas":[((q.get("arms") or {}).get("dense") or {}).get("review_quality") for q in tasks],"escopo":receipt.get("campaign_scope")}
    return out or {"estado":"Recibo presente sem métrica padronizada. Consulte o artefato original."}


def evidence(path, *, expected=None):
    if not safe_present(path):
        return {"arquivo":path,"estado":"ausente_na_edicao_publica","sha256":None}, {}
    h=digest(path)
    val=load(path)
    result={"arquivo":path,"sha256":h,"estado":"json_presente" if not expected else ("hash_confere_com_indice" if h==expected else "hash_diverge_do_indice")}
    if expected:
        result["sha256_do_indice"]=expected
    return result,val


def list_limits(receipt):
    limits=[]
    for k in ("limits","limitations","scope_limits","not_claimed","pending","provenance_scope","comparison_notes","scope","campaign_scope"):
        if k in receipt:
            v=receipt[k]
            if not isinstance(v,list):v=[v]
            limits.extend(compact(q,420) for q in v)
    for key,value in receipt.items():
        if value is False and re.search(r'(?i)(human|physical|external|extern|hardware|production|real_store|tokens|parity)',key):
            limits.append(f"Recibo registra {key}=false.")
    return unique(limits)[:14]


def build():
    base=load(REQUIREMENTS)
    art={r["id"]:r for r in load(ART_CODE)["chapters"]}
    studio={r["section"]:r for r in load(STUDIO_LEDGER)["chapters"]}
    index=load(STUDIO_CODE)["chapters"]
    core={r["id"]:r for r in base["requirements"]}
    assert set(core)==set(range(1,76)) and set(studio)==set(range(76,154)) and set(art)==set(range(154,194))
    basemap=table("docs/conformidade/nucleo.tsv")
    artmap=table("docs/conformidade/art-mecanismos.tsv")
    spec={}
    for i,label in re.findall(r"^#{2,3} (\d+)\. (.+)$",(ROOT/SPEC_ART).read_text(),re.M):
        spec[int(i)]=label
    if base["specification_sha256"]!=digest(SPEC_CORE):
        raise ValueError("O registro 1–75 não está alinhado ao SHA-256 da especificação.")
    if load(ART_CODE)["spec_sha256"]!=digest(SPEC_ART):
        raise ValueError("O registro 154–193 não está alinhado ao SHA-256 da especificação.")
    if len(index)!=78 or set(map(int,index))!=set(studio):
        raise ValueError("Índice Studio desalinhado.")
    rows=[]
    for i in range(1,194):
        limits=[]; evid=[]; artifact={}; docs=[]; tests=[]; cmds=[]; related=[]; paths=[]; algo=[]; criterion=""; original=""; testmark=""
        if i in core:
            r=core[i]; source=REQUIREMENTS; title=r["title"]; original=r["status"]
            paths=[p for p in basemap[i][0].split(";") if p]; algo=[basemap[i][1]]
            criterion=r.get("implemented_slice") or ""
            limits += [r["remaining"]] if r.get("remaining") else []
            acceptance=r.get("acceptance",[])
            for e in unique([q["evidence"] for q in acceptance if q.get("evidence")]):
                proof,val=evidence(e)
                evid.append(proof)
                if val:
                    if val.get("section")!=i:proof["estado"]="secao_incorreta";continue
                    if val.get("specification_sha256") not in {None,base["specification_sha256"]}:proof["estado"]="hash_da_especificacao_divergente";continue
                    cmds+=command_rows(val); limits+=list_limits(val);artifact[e]=extract_result(val)
            if acceptance:
                artifact["criterios_do_ledger"]=acceptance
            docs.append(SPEC_CORE)
            if original=="pending": status="pendente_no_ledger"
            elif original=="partial":status="parcial"
            elif artifact and evid and all(x["estado"]=="json_presente" for x in evid): status="recorte_com_evidencia"
            else: status="revisao_necessaria"
            testmark="Comandos/nomes dos logs históricos no recibo; este gerador não os executa."
        elif i in studio:
            r=studio[i]; q=index[str(i)]; source=STUDIO_LEDGER;title=r["title"];original=r["status"]
            criterion=q["criterion"];paths=[q["api"]];tests=[q["test"]];docs=[q["documentation"]]
            if i in {114,115}:
                paths += ["tools/creative-studio/core.js","tools/creative-studio/workbench.js","tools/creative-studio/reference-controls.js"]
                algo=["Documento canônico com mutações transacionais, serialização e renderização partilhados." if i==114 else "Estado local do documento, seleção hierárquica, câmera/gizmo e timeline de revisões; edição e renderização por controladores explícitos."]
            ep=q["evidence"]; proof,val=evidence(ep,expected=q.get("evidence_sha256"));evid.append(proof)
            # Older SG receipts may identify only the schema; when a recorded
            # section exists, a mismatch is a real integrity failure.
            if val.get("section",i)!=i:proof["estado"]="secao_incorreta";val={}
            if val:
                artifact[ep]=extract_result(val);cmds+=command_rows(val);limits+=list_limits(val)
            artifact["contagem_clausulas_declaradas"]=dict(Counter(x["status"] for x in r["requirements"]))
            docs.extend(q.get("reference_images",[]))
            status="recorte_com_evidencia" if val and proof["estado"] in {"hash_confere_com_indice","json_presente"} and original in {"complete","validated"} else "revisao_necessaria"
            testmark="Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida."
        else:
            r=art[i]; source=ART_CODE; title=spec[i]; original=r["status"]
            paths=[r["code"]];tests=[r["test"]]; docs=[r["documentation"],SPEC_ART]
            algo=artmap[i];criterion="Critérios de aceitação e contrato transversal no documento de Art Intelligence."
            ep=r["evidence"];proof,val=evidence(ep);evid.append(proof)
            if val.get("section")!=i:proof["estado"]="secao_incorreta";val={}
            if val:
                artifact[ep]=extract_result(val);cmds+=command_rows(val);limits+=list_limits(val)
            status="parcial" if original=="partial" or val.get("status")=="partial" else ("recorte_com_evidencia" if val and original=="validated" else "revisao_necessaria")
            testmark="Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural."
        if i in SLICED:
            limits.insert(0,SLICED[i])
            if i!=193 and status=="recorte_com_evidencia":
                status="parcial_com_evidencia"
        paths,tests,related=linked(paths,tests,related,cmds)
        file_nodes,module_docs=mechanisms(paths)
        if not algo:
            algo=module_docs or ["Sem algoritmo nomeado em fonte indexada; consulte os símbolos e a documentação indicada."]
        else:
            algo+=module_docs[:3]
        if status in {"recorte_com_evidencia","parcial_com_evidencia"} and (not file_nodes or not any(p["presente"] for p in file_nodes)):
            limits.insert(0,"Recibo histórico localizado, mas a entrada de implementação não foi mapeada com precisão.")
            status="revisao_necessaria"
        if any(not safe_present(p) for p in unique(tests+docs+paths)):
            limits.append("Um ou mais arquivos vinculados estão ausentes nesta edição; veja o inventário de links.")
        if i==115:limits.append(OMITTED)
        if not limits:
            limits.append("Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.")
        rows.append({
            "topico":i, "titulo":title, "status_auditado":status, "status_no_ledger":original,
            "fonte_do_status_declarado":source,"escopo":criterion, "arquivos_e_funcoes":file_nodes,
            "arquivos_correlatos_do_teste":[{"arquivo":p,"presente":safe_present(p)} for p in related],
            "algoritmos_ou_mecanismos":algo, "arquivos_de_teste":[{"arquivo":p,"presente":safe_present(p)} for p in tests],
            "testes_executados_registro_historico":cmds, "como_ler_os_testes":testmark,
            "resultados_registrados":artifact,"limitacoes":unique(limits),
            "evidencias":evid,"documentacao":[{"arquivo":p,"presente":safe_present(p)} for p in unique(docs)]
        })
    assert [r["topico"] for r in rows]==list(range(1,194))
    return {
        "schema":"mossrail.conformidade-publica/v1",
        "escopo":"Inventário verificável de código e provas do checkout público; não é certificação integral nem execução dos testes.",
        "fontes":{s:digest(s) for s in (REQUIREMENTS, STUDIO_CODE, STUDIO_LEDGER, ART_CODE, SPEC_CORE, SPEC_ART)},
        "politica":OMITTED,
        "contagem":dict(Counter(r["status_auditado"] for r in rows)),
        "topicos":rows
    }


def clean(x):
    return str(x).replace("|","\\|").replace("\n"," ").replace("<","&lt;").replace(">","&gt;")


def links(items):
    return " · ".join((f"[`{clean(p['arquivo'])}`](../../{p['arquivo']})" if p.get("presente",p.get("sha256") is not None) else f"`{clean(p['arquivo'])}` (ausente)") for p in items) or "Não mapeado."


def markdown(obj):
    lines=["# Matriz de conformidade Mossrail · 193 tópicos","",obj["escopo"],"",
           "[JSON completo e verificável](matriz.json) · [CSV](matriz.csv) · [Gerador](build_conformity_matrix.py)","","Conferência estrutural: `python3 docs/conformidade/build_conformity_matrix.py --check`.","",obj["politica"],"",
           "Os status originais aparecem separados do status auditado. **Recorte com evidência** significa apenas que o trecho implementado tem código e recibo localizáveis. Nunca significa que o tópico inteiro foi provado. **Parcial com evidência** identifica um limite material demonstrável. **Revisão necessária** pede correlação, conferência de integridade ou material ausente. **Pendente no ledger** não é uma afirmação de inexistência global: não há aceite registrado para o tópico.","",
           "Os recibos históricos indicam comandos, logs e resultados quando preservados. O gerador não reexecuta comandos. Verifique a execução da revisão pública na aba Actions e compare os resultados. Hash de recibo não é atestado de autoria, data ou resultado independente.","",
           "Resumo: "+", ".join(f"**{n}** {k.replace('_',' ')}" for k,n in obj["contagem"].items())+".","",
           "## Índice","","| Tópico | Status público |","|---|---|"]
    for r in obj["topicos"]:
        i=r["topico"];lines.append(f"| [{i} · {clean(r['titulo'])}](#topico-{i}) | {r['status_auditado'].replace('_',' ')} |")
    for r in obj["topicos"]:
        i=r["topico"]
        syms=[]
        for a in r["arquivos_e_funcoes"]:
            syms.extend(f"[`{s['nome']}`](../../{a['arquivo']}#L{s['linha']})" for s in a["simbolos"][:3])
        commands="; ".join(f"`{clean(q['comando_ou_log'])}`"+(f" → {q['saida_historica']}" if q["saida_historica"] is not None else "") for q in r["testes_executados_registro_historico"][:6])
        nresults={k:v for k,v in r["resultados_registrados"].items() if k!="criterios_do_ledger"}
        lines += ["",f'<a id="topico-{i}"></a>',f"## {i}. {clean(r['titulo'])}","",
                  f"- **Status:** {r['status_auditado'].replace('_',' ')}. Registro original: `{r['status_no_ledger']}`.",
                  f"- **Escopo:** {clean(r['escopo']) or 'Ver especificação; sem recorte aceito registrado.'}",
                  f"- **Código/funções:** {links(r['arquivos_e_funcoes'])}"+(" · "+", ".join(syms[:9]) if syms else ""),
                  f"- **Algoritmos/mecanismos:** {clean('; '.join(r['algoritmos_ou_mecanismos']))}",
                  f"- **Testes:** {links(r['arquivos_de_teste'])}"+(" · "+commands if commands else "")+f" {r['como_ler_os_testes']}",
                  f"- **Resultados:** {clean(compact(nresults,700)) if nresults else 'Nenhum resultado comprobatório registrado para este tópico.'}",
                  f"- **Limites:** {clean('; '.join(r['limitacoes'][:5]))}",
                  f"- **Recibos e documentação:** {links(r['evidencias'])} · {links(r['documentacao'])}",
        ]
    return "\n".join(lines)+"\n"


def csv_text(obj):
    f=io.StringIO(newline="")
    columns=["topico","titulo","status_auditado","status_no_ledger","escopo","arquivos_e_funcoes","algoritmos","testes","resultados","limitacoes","evidencias"]
    w=csv.DictWriter(f,fieldnames=columns)
    w.writeheader()
    for r in obj["topicos"]:
        def joined(vals):return " | ".join(map(str,vals))
        def pfiles(vals):return joined(x["arquivo"] for x in vals)
        entry= {k:r[k] for k in columns[:5]}
        entry.update(arquivos_e_funcoes=joined(f"{p['arquivo']}: "+", ".join(q["nome"] for q in p["simbolos"][:8]) for p in r["arquivos_e_funcoes"]),
                     algoritmos=joined(r["algoritmos_ou_mecanismos"]),
                     testes=pfiles(r["arquivos_de_teste"])+" "+joined(c["comando_ou_log"] for c in r["testes_executados_registro_historico"]),
                     resultados=compact(r["resultados_registrados"],2200),limitacoes=joined(r["limitacoes"]),evidencias=pfiles(r["evidencias"]))
        # Protect spreadsheet users from formula injection in future ledger data.
        w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(("=","-","+","@")) else v) for k,v in entry.items()})
    return f.getvalue()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true",help="Do not modify files; fail if generated bytes differ.")
    args=p.parse_args()
    obj=build()
    target=ROOT/"docs/conformidade"
    outputs={"README.md":markdown(obj),"matriz.json":json.dumps(obj,ensure_ascii=False,indent=2)+"\n","matriz.csv":csv_text(obj)}
    if args.check:
        bad=[k for k,v in outputs.items() if not (target/k).is_file() or (target/k).read_bytes()!=v.encode()]
        if bad: raise SystemExit("Matriz divergente: "+", ".join(bad))
    else:
        for k,v in outputs.items():(target/k).write_bytes(v.encode())
    print(json.dumps({"topicos":len(obj["topicos"]),**obj["contagem"]},ensure_ascii=False))


if __name__=="__main__":
    main()
