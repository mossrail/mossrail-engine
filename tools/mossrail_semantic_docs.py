"""Bounded, filesystem-free semantic projection of a Markdown/text document."""
import posixpath
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from asset_inventory import CATEGORY, InventoryError
from scene_dependencies import pointer, ref_path

MAX_BYTES = 512 * 1024
MAX_LINES = 12000
MAX_HEADINGS = 1024
MAX_REFS = 4096
MAX_LINE = 8192
DOCTYPE = {".md", ".markdown", ".txt"}
CODE = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".js", ".jsx", ".mjs", ".cjs", ".ts",
        ".tsx", ".py", ".sh", ".rs", ".go", ".java", ".kt", ".glsl", ".vert", ".frag", ".css", ".html"}
ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+|$)(.*)$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
META = re.compile(r"^([a-z][a-z0-9_-]{0,31}):[ \t]+(.+)$")
DEFINITION = re.compile(r"^ {0,3}\[([^\]\n]{1,128})\]:[ \t]*(\S.*)$")
CODE_SPAN = re.compile(r"(?<!`)(`{1,16})(?!`)([^\n]{1,512}?)(?<!`)\1(?!`)")
LINK = re.compile(r"(!?)\[([^\]\n]{0,256})\]\(("
                  r"<[^<>\n]{1,1024}>|(?:[^()\s<>]|\([^()\s<>]{0,256}\)){1,1024}"
                  r")(?:[ \t]+[\"'][^\n]{0,256}?[\"'])?[ \t]*\)")
REF_LINK = re.compile(r"(!?)\[([^\]\n]{1,256})\]\[([^\]\n]{0,128})\]")
PATH_TOKEN = re.compile(r"(?:\./|\.\./)?[\w.\-/+#~]+", re.UNICODE)
CLEAN_HTML_COMMENT = re.compile(r"<!--|-->")


class SemanticDocError(InventoryError):
    pass


def need(ok, code, text):
    if not ok:
        raise SemanticDocError(code, text)


def compact(value, limit=128):
    cleaned = "".join(c if ord(c) >= 32 and ord(c) != 127 else " " for c in value)
    return " ".join(cleaned.split())[:limit].strip()


def slug(value):
    text = unicodedata.normalize("NFC", value.casefold())
    text = "".join(c for c in text if c in "_-" or c.isspace() or
                   unicodedata.category(c)[0] in "LMN")
    return re.sub(r"\s+", "-", text.strip())[:160] or "section"


def heading_id(file, anchor):
    return "heading:" + pointer([file, anchor])


def filename_suffix(file):
    return posixpath.splitext(file)[1].casefold()


def visible_lines(lines):
    """Yield only Markdown syntax/content outside fenced code and HTML comments."""
    fence = None
    comment = False
    for n, original in enumerate(lines, 1):
        if len(original) > MAX_LINE:
            # Excessively long prose/embedded payload is not inspected.
            # Keep parsing comment/fence boundaries on bounded start text.
            look = original[:MAX_LINE]
            long_line = True
        else:
            look, long_line = original, False
        p = FENCE.match(look)
        if fence:
            if p and p[1][0] == fence[0] and len(p[1]) >= fence[1] and not p[2].strip():
                fence = None
            continue
        if p and not comment:
            fence = (p[1][0], len(p[1]))
            continue
        pieces, start = [], 0
        for match in CLEAN_HTML_COMMENT.finditer(look):
            if match[0] == "<!--" and not comment:
                pieces.append(look[start:match.start()])
                comment = True
            elif match[0] == "-->" and comment:
                comment = False
                start = match.end()
        if not comment:
            pieces.append(look[start:])
        body = "".join(pieces)
        if not long_line:
            yield n, body


def frontmatter(lines):
    if not lines or lines[0].strip() != "---":
        return {}, 0
    end = next((i for i in range(1, min(32, len(lines))) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, 0
    result = {}
    for line in lines[1:end]:
        m = META.match(line)
        if not m or m[1] not in {"title", "summary", "description", "purpose", "project", "module", "tags"}:
            continue
        key, value = m[1], m[2].strip()
        if key == "tags":
            result[key] = [tag for raw in value.strip("[]").split(",")[:12]
                           if (tag := compact(raw.strip(" ' \""), 36))]
        elif key not in result and value and value not in ("|", ">"):
            result[key] = compact(value.strip("'\""), 180 if key in ("summary", "description", "purpose") else 128)
    return result, end + 1


def title_text(value):
    value = LINK.sub(lambda m: m[2], value)
    value = REF_LINK.sub(lambda m: m[2], value)
    value = CODE_SPAN.sub(lambda m: m[2], value)
    return compact(re.sub(r"(^|\s)#+[ \t]*$", "", value).strip(" *_"), 128) or "Seção"


def URL_role(path, image=False, inline=False):
    ext = filename_suffix(path)
    if image or CATEGORY.get(ext[1:]) in {"image", "model", "texture", "audio", "font", "video"}:
        return "doc-asset"
    if ext in CODE:
        return "doc-code"
    if inline and ext not in DOCTYPE:
        return "doc-file"
    return "doc-link"


def local_target(file, dest):
    """Resolve lexically. No path read, external network, or decoding to an absolute path."""
    raw = dest.strip()
    if raw.startswith("<") and raw.endswith(">"):
        raw = raw[1:-1]
    if not raw or len(raw) > 1024 or "\\" in raw or any(ord(c) < 32 or ord(c)==127 for c in raw):
        raise ValueError("Invalid Markdown destination.")
    parsed = urlsplit(raw)
    if parsed.netloc or parsed.scheme:
        return None
    path = unquote(parsed.path, errors="strict")
    if path.startswith("/") or "\\" in path or ":" in path:
        raise ValueError("Absolute Markdown project references are not allowed.")
    normalized = posixpath.normpath(posixpath.join(posixpath.dirname(file), path)) if path else file
    ref_path(normalized)
    anchor = unquote(parsed.fragment, errors="strict") if parsed.fragment else None
    if anchor and (len(anchor)>160 or any(ord(c)<32 or ord(c)==127 for c in anchor)):
        raise ValueError("Invalid Markdown anchor.")
    if anchor:
        anchor = unicodedata.normalize("NFC", anchor)
    return normalized, anchor


def parse(file, raw):
    """Return (symbol rows, graph edges, diagnostics), with 1-based inclusive line spans."""
    try:
        ref_path(file)
    except (InventoryError, TypeError) as exc:
        raise SemanticDocError("MR_DOC_PATH", "Use a permitted relative document path.") from exc
    suffix = filename_suffix(file)
    need(suffix in DOCTYPE, "MR_DOC_FORMAT", "Expected Markdown or plain text source.")
    need(isinstance(raw, (bytes, bytearray)) and len(raw)<=MAX_BYTES,
         "MR_DOC_LIMIT", "Document exceeds the 512 KiB byte limit or has an invalid input type.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise SemanticDocError("MR_DOC_ENCODING", "Document must be UTF-8 text.") from exc
    need("\0" not in text, "MR_DOC_ENCODING", "NUL bytes are not document text.")
    lines = text.splitlines()
    need(len(lines)<=MAX_LINES, "MR_DOC_LIMIT", "Document exceeds the 12,000-line limit.")
    fm, skip = frontmatter(lines)
    visible = [(i, s) for i,s in visible_lines(lines) if i>skip]
    definitions = {}
    for n, body in visible:
        if m := DEFINITION.match(body):
            # Reference definitions only take a lexical destination token.
            dest = m[2].partition(">")[0]+">" if m[2].startswith("<") and ">" in m[2] else m[2].split()[0]
            definitions.setdefault(m[1].casefold(), dest)

    headings, used, stack = [], set(), []
    detected = {}
    for i, (n, body) in enumerate(visible):
        m = ATX.match(body)
        if m:
            detected[n] = (len(m[1]), title_text(m[2]), n)
        elif i+1 < len(visible) and visible[i+1][0] == n+1:
            p = SETEXT.match(visible[i+1][1])
            if p and body.strip() and not body.lstrip().startswith(("-", "+", "*", ">", "|", "[")) and not DEFINITION.match(body):
                detected[n] = (1 if p[1][0]=="=" else 2, title_text(body), n+1)
    for n, (level, name, heading_end) in detected.items():
        need(len(headings)<MAX_HEADINGS, "MR_DOC_LIMIT", "Heading count exceeds budget.")
        base = slug(name)
        anchor, occurrence = base, 1
        while anchor in used:
            anchor = f"{base}-{occurrence}"
            occurrence += 1
        used.add(anchor)
        while stack and stack[-1]["level"] >= level:
            stack.pop()["end_line"] = n-1
        section = {"name": name, "level": level, "anchor": anchor, "line": n,
                   "heading_end": heading_end, "end_line": len(lines),
                   "parent": stack[-1]["anchor"] if stack else None}
        headings.append(section)
        stack.append(section)
    main_title = fm.get("title") or next((s["name"] for s in headings if s["level"]==1),
                                        headings[0]["name"] if headings else posixpath.basename(file))
    doc_id = "document:" + pointer([file, posixpath.splitext(posixpath.basename(file))[0]])
    doc = {"id":doc_id,"kind":"document","name":main_title,"file":file,"pointer":"",
           "meta":{"format":"markdown" if suffix!=".txt" else "text","line_count":len(lines),
                   "headings":len(headings),"local_references":0,"external_references":0,
                   **fm, "properties":sorted({"format","headings","line_count",*fm})}}
    rows, edges, diagnostics = {doc_id: doc}, [], []

    def add_edge(origin, kind, n, **attrs):
        need(len(edges)<MAX_REFS, "MR_DOC_LIMIT", "Documentation graph reference budget exceeded.")
        edges.append({"from":origin,"role":kind,"file":file,"pointer":pointer(["lines",n]),
                      "line":n, **attrs})

    def problem(code, n, message):
        need(len(diagnostics)<MAX_REFS, "MR_DOC_LIMIT", "Documentation diagnostic budget exceeded.")
        diagnostics.append({"code":code,"file":file,"pointer":pointer(["lines",n]),"line":n,"message":message})

    for s in headings:
        key = heading_id(file, s["anchor"])
        rows[key] = {"id":key,"kind":"heading","name":s["name"],"file":file,
                     "pointer":pointer(["lines",s["line"]]),
                     "meta":{k:v for k,v in s.items() if k!="name"} |
                     {"properties":["anchor","level","line","heading_end","end_line","parent"]}}
        add_edge(key,"declared-in",s["line"],target=doc_id)
        if s["parent"] is not None:
            add_edge(key,"section-parent",s["line"],target=heading_id(file,s["parent"]))

    def emit(origin, n, dest, image=False, inline=False):
        try:
            target = local_target(file,dest)
        except (InventoryError, ValueError, UnicodeError):
            problem("MR_DOC_REF_PATH",n,"Markdown reference is not an allowed workspace-relative path.")
            return
        if target is None:  # Don't store URIs, query strings, hosts or credentials.
            doc["meta"]["external_references"] += 1
            return
        path, anchor = target
        role = URL_role(path,image,inline)
        if path==file and anchor:
            add_edge(origin,role,n,target=heading_id(file,anchor),target_anchor=anchor)
            if anchor not in used:
                problem("MR_DOC_ANCHOR",n,"Local heading anchor does not exist in the selected document.")
        else:
            extra = {"target_anchor": anchor} if anchor and filename_suffix(path) in DOCTYPE else {}
            add_edge(origin,role,n,target_file=path,**extra)
        doc["meta"]["local_references"] += 1

    i = -1
    for n, body in visible:
        while i+1<len(headings) and headings[i+1]["line"]<=n:
            i+=1
        if not body or DEFINITION.match(body):
            continue
        origin = doc_id if i<0 else heading_id(file,headings[i]["anchor"])
        spans = list(CODE_SPAN.finditer(body))
        safe = list(body)
        for span in spans:
            value = span[2].strip()
            ext = filename_suffix(value)
            if PATH_TOKEN.fullmatch(value) and ext and (
                    ext in CODE or ext in DOCTYPE or ext.lstrip(".") in CATEGORY):
                emit(origin,n,value,inline=True)
            safe[span.start():span.end()] = " "*(span.end()-span.start())
        remaining = "".join(safe)
        for m in LINK.finditer(remaining):
            emit(origin,n,m[3],image=bool(m[1]))
        for m in REF_LINK.finditer(remaining):
            label = (m[3] or m[2]).casefold()
            if label in definitions:
                emit(origin,n,definitions[label],image=bool(m[1]))
    return rows, edges, diagnostics
