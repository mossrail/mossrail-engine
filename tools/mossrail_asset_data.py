"""Parse bounded local data/map assets without loading referenced resources."""
import csv
import io
import json
import math
import re
import tomllib
import xml.etree.ElementTree as ET

from mossrail_document import Fault, decode


LIMIT = 1024 * 1024
MAX_NODES = 32_768
MAX_DEPTH = 32
MAX_TEXT = 65_536
MAX_CSV_ROWS = 4096
MAX_CSV_COLS = 64
MAX_XML = 8192
DATA = {"json", "toml", "yaml", "yml", "csv"}
MAPS = {"tmx", "ldtk"}
CODE = "MR_ASSET_DATA"
SIGNED_NUMBER = re.compile(r"[+-][0-9]+(?:\.[0-9]+)?\Z")
BAD_XML = re.compile(r"<\s*!\s*(?:doctype|entity)\b", re.IGNORECASE | re.ASCII)


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def relative(value):
    return (type(value) is str and 1 <= len(value.encode("utf-8")) <= 512 and value.isprintable()
            and not any(mark in value for mark in (":", "\\", "%", "?", "#"))
            and all(part not in ("", ".", "..") and part.strip() == part for part in value.split("/")))


def json_shape(value):
    total = 0

    def visit(node, depth):
        nonlocal total
        total += 1
        need(total <= MAX_NODES and depth <= MAX_DEPTH, "Data exceeds its structural budget.")
        kind = type(node)
        if kind is str:
            need(len(node.encode("utf-8")) <= MAX_TEXT, "Data text exceeds its byte budget.")
        elif kind is int:
            need(-(2**63) <= node <= 2**64 - 1, "Data integer exceeds the supported range.")
        elif kind is float:
            need(math.isfinite(node), "Expected finite data numbers.")
        elif kind is dict:
            for name, item in node.items():
                need(type(name) is str and len(name.encode("utf-8")) <= 256,
                     "Expected bounded string data keys.")
                visit(item, depth + 1)
        elif kind is list:
            for item in node:
                visit(item, depth + 1)
        else:
            need(node is None or kind is bool, "Expected only JSON-compatible data types.")

    visit(value, 0)
    if type(value) in (dict, list):
        kind = "object" if type(value) is dict else "array"
    else:
        kind = "scalar"
    return kind, total


def canonical(value):
    output = (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                         separators=(",", ":")) + "\n").encode("utf-8")
    need(len(output) <= LIMIT, "Canonical data exceeds the output byte budget.")
    return output


def yaml_data(text):
    try:
        import yaml
    except ImportError:
        raise Fault(CODE, "YAML validation requires the local safe parser.") from None
    depth = count = 0
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            count += 1
            need(count <= MAX_NODES * 2, "YAML exceeds its parse event budget.")
            need(not isinstance(event, yaml.events.AliasEvent) and not getattr(event, "anchor", None)
                 and not getattr(event, "tag", None), "YAML aliases, anchors and explicit tags are not accepted.")
            if isinstance(event, (yaml.events.MappingStartEvent, yaml.events.SequenceStartEvent)):
                depth += 1
                need(depth <= MAX_DEPTH, "YAML exceeds its maximum nesting depth.")
            elif isinstance(event, (yaml.events.MappingEndEvent, yaml.events.SequenceEndEvent)):
                depth -= 1

        class StrictSafeLoader(yaml.SafeLoader):
            def construct_mapping(self, node, deep=False):
                result = {}
                for raw_key, raw_value in node.value:
                    key = self.construct_object(raw_key, deep=deep)
                    need(type(key) is str and key not in result and key != "<<",
                         "YAML mapping needs unique literal string keys.")
                    result[key] = self.construct_object(raw_value, deep=deep)
                return result

        return yaml.load(text, Loader=StrictSafeLoader)
    except (yaml.YAMLError, RecursionError, ValueError) as exc:
        raise Fault(CODE, "Invalid bounded YAML data.") from exc


def csv_data(text):
    def check(cell):
        need(len(cell.encode("utf-8")) <= MAX_TEXT
             and not any(ord(c) < 32 and c not in "\r\n\t" or ord(c) == 127 for c in cell),
             "CSV field contains unsupported bytes.")
        leading = cell.lstrip()
        need(not leading or leading[0] not in "=+-@" or SIGNED_NUMBER.fullmatch(leading) is not None,
             "CSV formula-like cells are not accepted.")
        return cell

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = [check(value) for value in next(reader, ())]
    need(1 <= len(header) <= MAX_CSV_COLS and len(set(header)) == len(header)
         and all(0 < len(name.encode("utf-8")) <= 256 and name.strip() == name and name.isprintable()
                 for name in header), "Expected distinct bounded CSV column names.")
    rows = []
    for row in reader:
        need(len(rows) < MAX_CSV_ROWS and len(row) == len(header), "Invalid CSV row or row budget.")
        rows.append({name: check(value) for name, value in zip(header, row)})
    return rows


def map_number(root, key, minimum, maximum):
    value = root.get(key)
    need(type(value) is str and re.fullmatch(r"[0-9]{1,5}", value) is not None,
         "Expected numeric TMX map dimensions.")
    result = int(value)
    need(minimum <= result <= maximum, "TMX map dimension is outside its budget.")
    return result


def tmx(text):
    need(not BAD_XML.search(text), "TMX declarations for DTDs and entities are disabled.")
    declaration = re.match(r"\s*<\?xml\s+([^?]*)\?>", text, re.ASCII)
    if declaration:
        encoding = re.search(r'''encoding\s*=\s*(["'])([^"']+)\1''', declaration.group(1), re.IGNORECASE)
        need(encoding is None or encoding.group(2).lower() in ("utf-8", "utf8"),
             "Only UTF-8 TMX declarations are accepted.")
    root = ET.fromstring(text)
    need(root.tag == "map" and root.get("orientation") in ("orthogonal", "isometric", "staggered", "hexagonal")
         and root.get("infinite", "0") in ("0", "1"), "Expected a declared TMX map.")
    infinite = root.get("infinite", "0") == "1"
    floor = 0 if infinite else 1
    width, height = (map_number(root, key, floor, 16384) for key in ("width", "height"))
    tile_w, tile_h = (map_number(root, key, 1, 4096) for key in ("tilewidth", "tileheight"))
    stack = [(root, 0)]
    count = 0
    references = []
    while stack:
        item, depth = stack.pop()
        count += 1
        need(depth <= MAX_DEPTH and count <= MAX_XML, "TMX structure exceeds its budget.")
        for attribute in ("source", "template"):
            if attribute in item.attrib:
                need(relative(item.attrib[attribute]), "TMX source references must be local relative paths.")
                references.append(item.attrib[attribute])
        stack.extend((child, depth + 1) for child in item)
    return {"width": width, "height": height, "tile_width": tile_w, "tile_height": tile_h,
            "orientation": root.get("orientation"), "infinite": infinite,
            "xml_elements": count, "external_references_not_loaded": len(references),
            "declared_references": sorted(set(references))}


def ldtk(value):
    need(type(value) is dict and type(value.get("jsonVersion")) is str
         and re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}", value["jsonVersion"]) is not None
         and type(value.get("levels")) is list and len(value["levels"]) <= 128
         and type(value.get("defs")) is dict, "Expected a declared LDtk JSON project.")
    ids = set()
    references = []
    for level in value["levels"]:
        need(type(level) is dict and type(level.get("identifier")) is str
             and 1 <= len(level["identifier"].encode("utf-8")) <= 128 and level["identifier"] not in ids,
             "Expected unique declared LDtk level identifiers.")
        ids.add(level["identifier"])
        ext = level.get("externalRelPath")
        if ext is not None:
            need(relative(ext), "LDtk external levels must be local relative paths.")
            references.append(ext)
    return {"levels": len(ids), "json_version": value["jsonVersion"],
            "external_references_not_loaded": len(references), "declared_references": sorted(set(references))}


def build(raw, ext, profile):
    """Return local artifact bytes and structural metadata; do not resolve asset links."""
    need(type(ext) is str, "Expected a recognized data or map extension.")
    ext = ext.removeprefix(".").lower()
    need(ext in DATA | MAPS and type(raw) is bytes and 0 < len(raw) <= LIMIT and type(profile) is dict,
         "Expected bounded data bytes and a pipeline profile.")
    try:
        text = raw.decode("utf-8-sig")
        if ext == "tmx":
            return ({"tmx": raw}, {"category": "map", "format": ext, **tmx(text)})
        if ext in ("json", "ldtk"):
            data = decode(text.encode("utf-8"))
        elif ext == "toml":
            data = tomllib.loads(text)
        elif ext in ("yaml", "yml"):
            data = yaml_data(text)
        else:
            data = csv_data(text)
        kind, nodes = json_shape(data)
        meta = {"category": "map" if ext in MAPS else "data", "format": ext,
                "kind": kind, "data_nodes": nodes}
        suffix = "json"
        if ext == "ldtk":
            meta.update(ldtk(data))
            suffix = "ldtk"
        if ext == "csv":
            meta["rows"] = len(data)
        return {suffix: canonical(data)}, meta
    except Fault as exc:
        if exc.data.get("code") == CODE:
            raise
        raise Fault(CODE, "Invalid bounded local data or map asset.") from None
    except (ValueError, TypeError, RecursionError, csv.Error, ET.ParseError, OverflowError):
        raise Fault(CODE, "Invalid bounded local data or map asset.") from None
