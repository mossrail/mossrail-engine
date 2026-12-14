#!/usr/bin/env python3
"""Round-trip a Mossrail v1 catalog through a bounded, formula-safe CSV."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import re
import sys

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, decode, encode, write_new


CODE = "MR_LOCALIZATION_EXCHANGE"
MAX_BYTES = 1024 * 1024
MAX_ROWS = 8192
HEADER = ("kind", "locale", "key", "form", "value")
FORMS = ("zero", "one", "two", "few", "many", "other")
ALPHA = re.compile(r"[A-Za-z]+\Z")
ALNUM = re.compile(r"[A-Za-z0-9]+\Z")


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def utf8(value, limit, minimum=0):
    return type(value) is str and minimum <= len(value.encode("utf-8")) <= limit


def locale(value):
    if not utf8(value, 128, 2):
        return False
    parts = value.lower().split("-")
    first, rest = parts[0], parts[1:]
    if not (2 <= len(first) <= 8 and ALPHA.fullmatch(first)):
        return False
    # Mirrors the engine's bounded BCP-47 subset; retain original spelling.
    extension = private = region = False
    members = 0
    singletons, variants = set(), set()
    for i, tag in enumerate(rest):
        if not (1 <= len(tag) <= 8 and ALNUM.fullmatch(tag)):
            return False
        if not private and len(tag) == 1:
            if extension and members == 0 or tag in singletons:
                return False
            singletons.add(tag)
            extension, private, members = True, tag == "x", 0
        elif extension:
            members += 1
        elif i == 0 and len(tag) == 4 and ALPHA.fullmatch(tag):
            pass
        elif not region and not variants and (len(tag) == 2 and ALPHA.fullmatch(tag) or
                                               len(tag) == 3 and tag.isdigit()):
            region = True
        elif (len(tag) >= 5 or len(tag) == 4 and tag[0].isdigit()) and tag not in variants:
            variants.add(tag)
        else:
            return False
    return (not extension or members > 0) and value.lower() != "en-xa"


def asset(value):
    if not utf8(value, 512, 1) or any(ord(c) < 32 or ord(c) == 127 or c in ":\\%?#" for c in value):
        return False
    return all(part not in ("", ".", "..") and not part.startswith(" ") and not part.endswith(" ")
               for part in value.split("/"))


def validate(doc):
    need(type(doc) is dict and {"version", "fallback", "locales"} <= doc.keys() <=
         {"version", "fallback", "locales", "assets"} and type(doc["version"]) is int and doc["version"] == 1,
         "Expected an exact v1 localization catalog.")
    tables = doc["locales"]
    need(type(tables) is dict and 1 <= len(tables) <= 128 and all(locale(name) for name in tables)
         and len({name.lower() for name in tables}) == len(tables),
         "Expected distinct valid locale dictionaries.")
    configured = {name.lower() for name in tables}
    need(locale(doc["fallback"]) and doc["fallback"].lower() in configured,
         "Catalog fallback must name a declared locale.")
    assets = doc.get("assets", {})
    need(type(assets) is dict and len(assets) <= 128 and all(locale(name) and name.lower() in configured
         for name in assets) and len({name.lower() for name in assets}) == len(assets),
         "Localized assets must name distinct declared locales.")
    for is_asset, dictionaries in ((False, tables), (True, assets)):
        for entries in dictionaries.values():
            need(type(entries) is dict and all(utf8(key, 128, 1) for key in entries),
                 "Expected bounded localization keys.")
            for value in entries.values():
                if is_asset:
                    need(asset(value), "Localized asset path must be a bounded project-relative path.")
                elif type(value) is dict:
                    need("other" in value and set(value) <= set(FORMS)
                         and all(utf8(phrase, 16384) for phrase in value.values()),
                         "Expected valid plural categories including other.")
                else:
                    need(utf8(value, 16384), "Expected bounded localization message text.")
    return doc


def cell(text):
    # Even interpreted by a spreadsheet, this cell starts with a literal j,
    # never a formula character, leading space, apostrophe, or control code.
    return "j:" + json.dumps(text, ensure_ascii=False)


def literal(raw):
    need(raw.startswith("j:"), "Untrusted text cells require the literal JSON-string prefix.")
    value = json.loads(raw[2:])
    need(type(value) is str, "Expected a literal JSON string in a text cell.")
    return value


def export_csv(doc):
    validate(doc)
    rows = [("meta", "", "fallback", "", cell(doc["fallback"])),
            ("meta", "", "assets", "", "yes" if "assets" in doc else "no")]
    for language, dictionary in sorted(doc["locales"].items()):
        rows.append(("locale", language, "", "", ""))
        for key, value in sorted(dictionary.items()):
            if type(value) is dict:
                rows.extend(("plural", language, cell(key), form, cell(text)) for form, text in sorted(value.items()))
            else:
                rows.append(("scalar", language, cell(key), "", cell(value)))
    for language, dictionary in sorted(doc.get("assets", {}).items()):
        rows.append(("asset-locale", language, "", "", ""))
        rows.extend(("asset", language, cell(key), "", cell(value)) for key, value in sorted(dictionary.items()))
    need(len(rows) <= MAX_ROWS, "Localization exchange exceeds its CSV row budget.")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def import_csv(data, fallback):
    rows = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    need(tuple(next(rows, ())) == HEADER, "Expected the exact localization CSV header.")
    meta, texts, assets, entries = {}, {}, {}, []
    for i, row in enumerate(rows):
        need(i < MAX_ROWS and len(row) == len(HEADER), "Invalid localization CSV row or row budget.")
        kind, language, key, form, value = row
        if kind == "meta":
            need(not language and not form and key in ("fallback", "assets") and key not in meta,
                 "Invalid or duplicate localization metadata.")
            meta[key] = literal(value) if key == "fallback" else value
        elif kind in ("locale", "asset-locale"):
            bucket = texts if kind == "locale" else assets
            need(locale(language) and not key and not form and not value and language not in bucket,
                 "Invalid or duplicate locale declaration.")
            bucket[language] = {}
        else:
            need(kind in ("scalar", "plural", "asset") and locale(language)
                 and (form in FORMS if kind == "plural" else not form), "Invalid localization entry row.")
            entries.append((kind, language, literal(key), form, literal(value)))
    need(meta.get("fallback") == fallback and locale(fallback) and meta.get("assets") in ("yes", "no")
         and (meta["assets"] == "yes" or not assets), "CSV fallback or assets metadata does not match.")
    for kind, name, key, form, value in entries:
        bucket = assets if kind == "asset" else texts
        need(name in bucket, "Localization entry has no locale declaration.")
        dictionary = bucket[name]
        if kind == "plural":
            value_table = dictionary.setdefault(key, {})
            need(type(value_table) is dict and form not in value_table,
                 "Duplicate plural form or conflicting scalar/plural entry.")
            value_table[form] = value
        else:
            need(key not in dictionary, "Duplicate or conflicting localization entry.")
            dictionary[key] = value
    doc = {"version": 1, "fallback": fallback, "locales": texts}
    if meta["assets"] == "yes":
        doc["assets"] = assets
    return validate(doc)


def safe_path(value):
    raw = os.fspath(value)
    need(type(raw) is str and raw.rsplit("/", 1)[-1] not in ("", ".", "..")
         and raw.isprintable(), "Expected an explicit local file path.")
    path = Path(raw)
    need(bool(path.name) and ".." not in path.parts, "Expected an explicit local file path.")
    return Path(os.path.abspath(path))


def transform(operation, source, destination, fallback=None):
    try:
        source, destination = safe_path(source), safe_path(destination)
        with project_root(source.parent) as parent, file_fd(parent, source.name) as (fd, info):
            need(0 < info.st_size <= MAX_BYTES, "Localization input exceeds its 1 MiB byte budget.")
            with os.fdopen(os.dup(fd), "rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            need(len(raw) == info.st_size, "Localization input changed while reading.")
        if operation == "export":
            output = export_csv(decode(raw))
        elif operation == "import":
            output = encode(import_csv(raw, fallback))
        else:
            raise Fault(CODE, "Unsupported localization exchange operation.")
        need(len(output) <= MAX_BYTES, "Localization output exceeds its 1 MiB byte budget.")
        with project_root(destination.parent) as parent:
            write_new(parent, destination.name, output, mode=0o600)
    except (InventoryError, OSError, ValueError, TypeError, csv.Error, RecursionError, Fault) as exc:
        if isinstance(exc, Fault) and exc.data["code"] == CODE:
            raise
        raise Fault(CODE, "Cannot exchange the local catalog without changing an existing file.") from None
    return {"operation": operation, "bytes": len(output), "output": str(destination)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    for verb in ("export", "import"):
        command = sub.add_parser(verb)
        command.add_argument("source")
        command.add_argument("--out", required=True)
        if verb == "import":
            command.add_argument("--fallback", required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(transform(args.operation, args.source, args.out, getattr(args, "fallback", None))))
    except Fault as exc:
        print(json.dumps({"diagnostics": [exc.data]}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
