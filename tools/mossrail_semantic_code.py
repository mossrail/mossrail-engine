"""Bounded offline C/C++ source index. Never reads a file or invokes a compiler."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import posixpath
import re

SCHEMA = "mossrail.semantic-code/v1"
SUFFIXES = (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl", ".ipp", ".tpp")
MAX_FILES, MAX_BYTES, MAX_FILE, MAX_TOKENS = 256, 4*1024*1024, 512*1024, 240_000
MAX_SYMBOLS, MAX_RELATIONS, MAX_DIAGNOSTICS = 12_000, 24_000, 500
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
CHUNK = re.compile(r"[A-Za-z_][A-Za-z_0-9]*|[0-9]+(?:[A-Za-z_0-9'.]*)|::|->|&&|\.\.\.|[^\s]")
RAW = re.compile(r'(?:u8|u|U|L)?R"([^ ()\\\t\r\n]{0,16})\(')
INCLUDE = re.compile(r'^\s*#\s*include\s*([<"])([^>"\r\n]+)[>"]')
KEYWORDS = set(("if else for while switch case do return throw sizeof alignof decltype noexcept requires "
                "static_assert typeid new delete catch operator static_cast const_cast dynamic_cast "
                "reinterpret_cast using typedef namespace class struct union enum template public private "
                "protected default const volatile typename auto void int char short long signed unsigned "
                "float double bool inline static virtual extern friend mutable constexpr consteval constinit").split())
TYPE_WORDS = {"void","int","char","short","long","signed","unsigned","float","double","bool","wchar_t",
              "char8_t","char16_t","char32_t","const","volatile","auto","decltype"}
TYPE_KIND = {"struct","class","enum","union","alias"}


class SemanticCodeError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def supported(path):
    return isinstance(path,str) and path.lower().endswith(SUFFIXES)


def path_ok(path):
    return (isinstance(path,str) and 0 < len(path) <= 512 and not any(c in path for c in "\\:\0")
            and all(part and part not in (".","..") and not part.startswith(".")
                    and all(ord(c)>=32 and not 0xd800<=ord(c)<=0xdfff for c in part) for part in path.split("/")))


def symbol_id(kind, qualified, signature="", private=""):
    raw = "\0".join((kind,qualified,signature,private)).encode("utf-8")
    return "cpp:" + hashlib.sha256(raw).hexdigest()[:24]


@dataclass(frozen=True)
class Token:
    value: str
    line: int


def lex(text, diagnostic):
    tokens, includes = [], []
    line, i, bol = 1, 0, True
    condition=False
    while i < len(text):
        ch=text[i]
        if ch.isspace():
            if ch=="\n":
                line+=1;bol=True
            i+=1;continue
        if ch=="#" and bol:
            first=i; origin=line
            while True:
                end=text.find("\n",i)
                if end<0:
                    i=len(text);break
                i=end+1;line+=1
                if text[first:end].rstrip("\r").endswith("\\"):
                    continue
                break
            directive=re.sub(r"\\\r?\n","",text[first:i])
            m=INCLUDE.match(directive)
            if m:
                includes.append((m[2],m[1]=="<",origin))
            if re.match(r"^\s*#\s*(if|ifdef|ifndef)\b",directive):
                condition=True
            bol=True
            continue
        bol=False
        if text.startswith("//",i):
            end=text.find("\n",i)
            i=len(text) if end<0 else end
            continue
        if text.startswith("/*",i):
            end=text.find("*/",i+2)
            if end<0:
                diagnostic("MR_CODE_COMMENT",line,"Comentário sem fechamento.");break
            line+=text.count("\n",i,end+2);i=end+2
            continue
        raw=RAW.match(text,i) if ch in "RuUL" else None
        if raw:
            end_marker=")"+raw[1]+'"'
            end=text.find(end_marker,raw.end())
            if end<0:
                diagnostic("MR_CODE_STRING",line,"Literal raw sem fechamento.");break
            tokens.append(Token("@literal",line))
            end+=len(end_marker);line+=text.count("\n",i,end);i=end
            continue
        if ch in "'\"":
            tokens.append(Token("@literal",line))
            start=line;i+=1;closed=False
            while i<len(text):
                if text[i]==ch:
                    i+=1;closed=True;break
                if text[i]=="\n":
                    break
                if text[i]=="\\" and i+1<len(text):
                    line+=int(text[i+1]=="\n");i+=2
                else:
                    i+=1
            if not closed:
                diagnostic("MR_CODE_STRING",start,"Literal sem fechamento.")
            continue
        m=CHUNK.match(text,i)
        if not m:
            i+=1;continue
        tokens.append(Token(m[0],line));i=m.end()
    if condition:
        diagnostic("MR_CODE_CONDITIONAL",1,"Diretivas condicionais não são avaliadas; ambos os caminhos podem aparecer.")
    return tokens,includes


def match_pairs(tokens, diagnostic):
    pairs,stack={},[]
    expected={")":"(","]":"[","}":"{"}
    for i,t in enumerate(tokens):
        v=t.value
        if v in ("(","[","{"):
            stack.append((v,i))
        elif v in expected:
            if not stack or stack[-1][0]!=expected[v]:
                diagnostic("MR_CODE_DELIMITER",t.line,"Delimitador de fechamento sem par.")
                continue
            j=stack.pop()[1];pairs[j]=i
    for _,i in stack[:8]:
        diagnostic("MR_CODE_DELIMITER",tokens[i].line,"Delimitador de abertura sem par.")
    return pairs


def ident(v):
    return bool(WORD.fullmatch(v)) and v not in KEYWORDS and len(v)<=128


def split_form(tokens):
    out=[];left=0;angle=paren=bracket=brace=0
    for i,s in enumerate(tokens):
        if s=="," and angle==paren==bracket==brace==0:
            out.append(tokens[left:i]);left=i+1
        elif s=="<":
            angle+=1
        elif s==">":
            angle=max(0,angle-1)
        elif s=="(":
            paren+=1
        elif s==")":
            paren=max(0,paren-1)
        elif s=="[":
            bracket+=1
        elif s=="]":
            bracket=max(0,bracket-1)
        elif s=="{":
            brace+=1
        elif s=="}":
            brace=max(0,brace-1)
    if left<len(tokens):
        out.append(tokens[left:])
    return out


def param_forms(raw):
    if raw==["void"]:
        return [],0
    result=[];required=0
    for field in split_form(raw):
        if "=" in field:
            before=field[:field.index("=")]
        else:
            before=field;required+=int("..." not in before)
        # Remove common trailing parameter-name spelling, keeping qualified or sole types.
        if (len(before)>1 and ident(before[-1]) and before[-2]!="::"
                and any(t not in {"const","volatile","typename","struct","class","enum"} for t in before[:-1])):
            before=before[:-1]
        if before:
            result.append(" ".join(before))
    return result,required


def strip_prefix(items):
    while len(items)>1 and items[0] in ("public","private","protected") and items[1]==":":
        items=items[2:]
    while items and items[0]=="template" and len(items)>1 and items[1]=="<":
        level=0
        stop=None
        for i,s in enumerate(items[1:],1):
            level+=(s=="<")-(s==">")
            if level==0:stop=i+1;break
        if stop is None:break
        items=items[stop:]
    return items


def qid(tokens, i, lower=0):
    parts=[tokens[i].value]
    j=i-1
    while len(parts)<40 and j-1>=lower and tokens[j].value=="::" and ident(tokens[j-1].value):
        parts.insert(0,tokens[j-1].value);j-=2
    explicit=j>=lower and tokens[j].value=="::"
    return parts, j-int(explicit)+1, explicit


class SourceIndex:
    def __init__(self):
        self.symbols={}
        self.units={}
        self.relations=[]
        self.diagnostics=[]
        self.totals=defaultdict(int)
        self.refs=[]
        self.rel_seen=set()

    def diag(self,file,code,line,message):
        if len(self.diagnostics)<MAX_DIAGNOSTICS:
            self.diagnostics.append({"code":code,"file":file,"line":line,"message":message})
        else:
            self.totals["diagnostics_omitted"]+=1

    def add(self,file,line,kind,scopes,name,definition,signature="",parameters=None,arity=None,private=""):
        qualified="::".join((*scopes,name))
        key=symbol_id(kind,qualified,signature,private)
        item=self.symbols.get(key)
        local={"file":file,"line":line,"definition":definition}
        if item is not None:
            if local not in item["locations"]:
                if len(item["locations"])<64:item["locations"].append(local)
                else:self.totals["locations_omitted"]+=1
            item["definition"]|=definition
            if arity and item.get("arity"):
                item["arity"]["min"]=min(item["arity"]["min"],arity["min"])
            return key
        if len(self.symbols)>=MAX_SYMBOLS:
            raise SemanticCodeError("MR_CODE_LIMIT","Too many C/C++ symbols.")
        item={"id":key,"kind":kind,"name":name,"qualified":qualified,"file":file,"line":line,
              "definition":definition,"locations":[local],"scope":list(scopes), "file_local":bool(private)}
        if kind=="function":
            item.update(signature=signature,parameters=parameters,arity=arity)
        self.symbols[key]=item
        return key

    def function_candidate(self,tokens,start,end,pairs,scopes):
        for i in range(start+1,end):
            if tokens[i].value!="(" or i not in pairs or pairs[i]>=end:
                continue
            last=i-1
            if not ident(tokens[last].value):
                continue
            parts, first, absolute=qid(tokens,last,start)
            destructor=first>start and tokens[first-1].value=="~"
            if destructor:
                parts[-1]="~"+parts[-1];first-=1
                q=first-1
                while len(parts)<40 and q-1>=start and tokens[q].value=="::" and ident(tokens[q-1].value):
                    parts.insert(0,tokens[q-1].value);q-=2
                first=q+1
            prefix=strip_prefix([t.value for t in tokens[start:first]])
            constructor=parts[-1].lstrip("~")==((parts[-2] if len(parts)>1 else scopes[-1] if scopes else None))
            if ("=" in prefix or any(x in prefix for x in ("return","using","typedef","static_assert"))
                    or (not prefix and not constructor)):
                continue
            if len(prefix)>180:
                return None
            raw=[t.value for t in tokens[i+1:pairs[i]]]
            if raw and (raw[0]=="@literal" or raw[0][0].isdigit()):
                continue
            parameters,min_args=param_forms(raw)
            if len(parameters)>80 or sum(map(len,parameters))>1200:
                return None
            tail=[t.value for t in tokens[pairs[i]+1:end]]
            qualifiers=[]
            for t in tail:
                if t in ("const","volatile","&","&&"):
                    qualifiers.append(t)
                else: break
            scope=(*scopes,*parts[:-1]) if not absolute else tuple(parts[:-1])
            if scopes and parts[:-1] and tuple(parts[:-1][:len(scopes)])==scopes:
                scope=tuple(parts[:-1])
            sig="("+", ".join(parameters)+")"+(" "+" ".join(qualifiers) if qualifiers else "")
            return (parts[-1],scope,sig,parameters,min_args,("..." in raw),tokens[last].line,"static" in prefix)
        return None

    def scan(self,file,text):
        diag=lambda code,line,msg:self.diag(file,code,line,msg)
        tokens,includes=lex(text,diag)
        self.totals["tokens"]+=len(tokens)
        if self.totals["tokens"]>MAX_TOKENS:
            raise SemanticCodeError("MR_CODE_LIMIT","C/C++ token budget exceeded.")
        pairs=match_pairs(tokens,diag)
        self.units[file]=(tokens,pairs,includes)
        self.totals["includes"]+=len(includes)
        pending=[(0,len(tokens),(),False)]
        while pending:
            start,stop,scopes,members=pending.pop()
            if len(scopes)>40:
                diag("MR_CODE_DEPTH",tokens[start-1].line,"Profundidade de escopo acima do limite.")
                continue
            i=cursor=start
            while i<stop:
                v=tokens[i].value
                if v in ("(","[") and i in pairs:
                    i=pairs[i]+1;continue
                if v not in ("{",";","}"):
                    i+=1;continue
                segment=strip_prefix([t.value for t in tokens[cursor:i]])
                line=tokens[cursor].line if cursor<i else tokens[i].line
                block=v=="{" and i in pairs
                end=pairs[i] if block else i
                if segment and len(segment)<=1500:
                    self.parse_segment(file,line,tokens,pairs,cursor,i,end,segment,scopes,members,block,pending)
                i=end+1
                cursor=i

    def parse_segment(self,file,line,tokens,pairs,start,delimiter,end,segment,scopes,members,block,pending):
        prefix=segment[1:] if segment[0]=="inline" else segment
        if prefix and prefix[0]=="namespace" and block:
            names=prefix[1::2]
            if names and all(ident(x) for x in names) and all(x=="::" for x in prefix[2::2]):
                new=scopes
                for name in names:
                    self.add(file,line,"namespace",new,name,True)
                    new=(*new,name)
            elif len(prefix)==1:
                new=(*scopes,"(anonymous:"+file+")")
            else:
                return
            pending.append((delimiter+1,end,new,False))
            return
        if segment[0] in {"class","struct","union","enum"}:
            tag=segment[0]
            i=2 if tag=="enum" and len(segment)>1 and segment[1] in ("class","struct") else 1
            if i<len(segment) and ident(segment[i]) and (block or i==len(segment)-1):
                name=segment[i]
                key=self.add(file,line,tag,scopes,name,block)
                if block and tag!="enum":
                    pending.append((delimiter+1,end,(*scopes,name),True))
                if ":" in segment[i+1:]:
                    for base in split_form(segment[segment.index(":",i+1)+1:]):
                        names=[x for x in base if ident(x)]
                        if names:self.refs.append(("inherits",file,key,scopes,line,names[-1],names,False,None))
                return
        if len(segment)>2 and ((segment[0]=="using" and ident(segment[1]) and segment[2]=="=")
                               or segment[0]=="typedef" and ident(segment[-1])):
            name=segment[1] if segment[0]=="using" else segment[-1]
            key=self.add(file,line,"alias",scopes,name,True)
            self.refs.append(("region",file,key,scopes,start,delimiter,None,None,None))
            return
        f=self.function_candidate(tokens,start,delimiter,pairs,scopes) if "(" in segment else None
        if f:
            name,scope,sig,args,minimum,variadic,at,is_static=f
            # Inside a class the "static" keyword marks a member, not file linkage.
            private=file if (is_static and not members) or any(x.startswith("(anonymous:") for x in scope) else ""
            key=self.add(file,at,"function",scope,name,block,sig,args,{"min":minimum,"max":None if variadic else len(args)},private)
            self.refs.append(("region",file,key,scope,start,delimiter,None,None,None))
            if block:self.refs.append(("body",file,key,scope,delimiter+1,end,None,None,None))

    def add_relation(self,kind,source,target,file,line,**fields):
        k=(kind,source,target,file,line,fields.get("name"))
        if k in self.rel_seen:return
        if len(self.relations)>=MAX_RELATIONS:
            self.totals["relations_omitted"]+=1;return
        self.rel_seen.add(k)
        self.relations.append({"kind":kind,"source":source,"target":target,"file":file,"line":line,**fields})

    def link(self):
        qualified=defaultdict(list)
        short=defaultdict(list)
        for item in self.symbols.values():
            qualified[item["qualified"]].append(item)
            short[item["name"]].append(item)

        def resolve(file,scope,parts,absolute,kinds,arity=None):
            def select(group):
                group=[s for s in group if (kinds is None or s["kind"] in kinds)
                       and (not s["file_local"] or s["file"]==file)]
                if arity is not None:
                    matching=[s for s in group if not s.get("arity") or
                              s["arity"]["min"]<=arity and (s["arity"]["max"] is None or arity<=s["arity"]["max"])]
                    return matching
                return group
            suffix="::".join(parts)
            for i in ([0] if absolute else range(len(scope),-1,-1)):
                matches=select(qualified.get("::".join((*scope[:i],suffix)),[]))
                if matches:return matches
            if len(parts)!=1 or absolute:
                return []
            # A bare lexical token outside its declared scope is not evidence of binding.
            return []

        def reference(kind,file,key,line,parts,targets):
            target=targets[0]["id"] if len(targets)==1 else None
            tag="resolved" if target else "ambiguous" if targets else "unresolved"
            fields={"name":"::".join(parts),"resolution":tag}
            if len(targets)>1:fields["candidates"]=sorted(t["id"] for t in targets)[:8]
            self.add_relation(kind,key,target,file,line,**fields)

        for file,(_,_,includes) in self.units.items():
            for target,system,line in includes:
                options=[posixpath.normpath(posixpath.join(posixpath.dirname(file),target)),target] if not system else [target]
                seen=next((x for x in options if x in self.units),None)
                self.add_relation("include","file:"+file,"file:"+seen if seen else None,file,line,
                                  name=target,resolution="resolved" if seen else "external")
        for kind,file,key,scope,start,end,parts,absolute,arity in self.refs:
            if kind=="inherits":
                line, names=start, parts
                reference("inherits",file,key,line,names,resolve(file,scope,names,False,TYPE_KIND))
                continue
            tokens,pairs,_=self.units[file]
            for i in range(start,end):
                tok=tokens[i]
                if not ident(tok.value) or i+1<end and tokens[i+1].value=="::":
                    continue
                names,first,explicit=qid(tokens,i,start)
                member=first>start and tokens[first-1].value in (".","->")
                is_call=(kind=="body" and i+1<end and tokens[i+1].value=="(" and i+1 in pairs and pairs[i+1]<end)
                if is_call:
                    span=pairs[i+1]-i-2
                    arity=len(split_form([t.value for t in tokens[i+2:pairs[i+1]]])) if span<=1200 else None
                    targets=[] if member else resolve(file,scope,names,explicit,{"function"},arity)
                    if targets:
                        reference("call",file,key,tok.line,names,targets)
                    else:
                        constructors=[] if member else resolve(file,scope,names,explicit,TYPE_KIND)
                        if constructors:reference("use",file,key,tok.line,names,constructors)
                        else:reference("call",file,key,tok.line,names,[])
                    continue
                if not member and tok.value in short:
                    matches=resolve(file,scope,names,explicit,TYPE_KIND)
                    if matches and not (len(matches)==1 and matches[0]["id"]==key):
                        reference("use",file,key,tok.line,names,matches)

    def result(self):
        self.link()
        for s in self.symbols.values():
            s["locations"].sort(key=lambda loc:(not loc["definition"],loc["file"],loc["line"]))
            s["file"],s["line"]=(s["locations"][0][k] for k in ("file","line"))
        stats={"files":len(self.units),"symbols":len(self.symbols),"relations":len(self.relations),
               "diagnostics":len(self.diagnostics),**dict(self.totals)}
        return {"schema":SCHEMA,"mode":"lexical-cpp-bounded", "counts":stats,
                "symbols":sorted(self.symbols.values(),key=lambda s:(s["qualified"],s["kind"],s.get("signature",""),s["id"])),
                "relations":sorted(self.relations,key=lambda r:(r["file"],r["line"],r["kind"],r["source"],r.get("name",""))),
                "diagnostics":sorted(self.diagnostics,key=lambda d:(d["file"],d["line"],d["code"]))}


PROJECTION = "mossrail.semantic-code-file/v1"


def parse_source(path,text):
    """Return deterministic JSON-ready file data; consumes only caller-provided bytes."""
    if not path_ok(path) or not supported(path):
        raise SemanticCodeError("MR_CODE_PATH","Expected a supported workspace-relative C/C++ path.")
    if type(text) not in (str,bytes):
        raise SemanticCodeError("MR_CODE_INPUT","Expected source text or UTF-8 bytes.")
    if type(text) is str and len(text)>MAX_FILE or type(text) is bytes and len(text)>MAX_FILE:
        raise SemanticCodeError("MR_CODE_LIMIT","C/C++ file exceeds 512 KiB.")
    try:
        raw=text.encode("utf-8") if type(text) is str else text
        content=raw.decode("utf-8")
    except UnicodeError:
        size=len(text)
        return {"schema":PROJECTION,"path":path,"bytes":size,"tokens":[],"pairs":{},"includes":[],"symbols":[],
                "references":[],"diagnostics":[{"code":"MR_CODE_UTF8","file":path,"line":1,
                    "message":"Fonte não é UTF-8 válida."}],"counts":{"tokens":0,"includes":0}}
    if len(raw)>MAX_FILE:
        raise SemanticCodeError("MR_CODE_LIMIT","C/C++ file exceeds 512 KiB.")
    source=SourceIndex()
    source.scan(path,content)
    tokens,pairs,includes=source.units[path]
    return {"schema":PROJECTION,"path":path,"bytes":len(raw),"tokens":[[t.value,t.line] for t in tokens],
            "pairs":{str(k):v for k,v in pairs.items()},"includes":[list(row) for row in includes],
            "symbols":list(source.symbols.values()),"references":[list(r) for r in source.refs],
            "diagnostics":source.diagnostics,"counts":dict(source.totals)}


def source_order(mapping):
    if not isinstance(mapping,Mapping) or len(mapping)>MAX_FILES:
        raise SemanticCodeError("MR_CODE_LIMIT","Expected at most 256 sources.")
    if any(not path_ok(path) or not supported(path) for path in mapping):
        raise SemanticCodeError("MR_CODE_PATH","Invalid workspace-relative C/C++ path.")
    return sorted(mapping)


def link_projections(mapping):
    """Link trusted values from parse_source without changing any cached projection."""
    merged=SourceIndex()
    used_bytes=0
    for path in source_order(mapping):
        p=mapping[path]
        if not isinstance(p,dict) or p.get("schema")!=PROJECTION or p.get("path")!=path:
            raise SemanticCodeError("MR_CODE_PROJECTION","Expected a parser projection for every stated path.")
        used_bytes+=p["bytes"]
        if used_bytes>MAX_BYTES:
            raise SemanticCodeError("MR_CODE_LIMIT","Aggregate C/C++ source exceeds 4 MiB.")
        for k,v in p["counts"].items():merged.totals[k]+=v
        if merged.totals["tokens"]>MAX_TOKENS:
            raise SemanticCodeError("MR_CODE_LIMIT","Aggregate C/C++ token budget exceeded.")
        merged.units[path]=([Token(v,line) for v,line in p["tokens"]],
                            {int(k):v for k,v in p["pairs"].items()},p["includes"])
        for d in p["diagnostics"]:
            merged.diag(d["file"],d["code"],d["line"],d["message"])
        for kind,file,key,scope,start,end,parts,explicit,arity in p["references"]:
            merged.refs.append((kind,file,key,tuple(scope),start,end,parts,explicit,arity))
        for item in p["symbols"]:
            for loc in item["locations"]:
                merged.add(loc["file"],loc["line"],item["kind"],tuple(item["scope"]),item["name"],
                           loc["definition"],item.get("signature",""),item.get("parameters"),
                           dict(item["arity"]) if "arity" in item else None,
                           item["file"] if item["file_local"] else "")
    merged.totals["source_bytes"]=used_bytes
    return merged.result()


def index_sources(sources):
    """Convenience path for a bounded mapping of relative C/C++ source contents."""
    return link_projections({p:parse_source(p,sources[p]) for p in source_order(sources)})
