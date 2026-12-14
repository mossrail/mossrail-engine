#!/usr/bin/env python3
"""Integration gate for the repository tree defined by Mossrail specification §70."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SUFFIX = {'.cc', '.cpp', '.c', '.h', '.hpp', '.hh', '.js', '.mjs', '.cjs',
                 '.ts', '.tsx', '.jsx', '.py', '.sh', '.bash', '.css', '.html',
                 '.wat', '.rs', '.lua', '.gd'}
DATA_NAMESPACES = {'schemas', 'examples', 'packages', 'templates'}
DATA_SUFFIX = {'.json', '.yaml', '.yml', '.toml', '.jsonl', '.cfg', '.mml', '.txt', '.html'}
DOC_SUFFIX = {'.md', '.rst', '.txt'}
MATURITY = {'stable', 'partial', 'experimental', 'reserved'}
ENTRY_KINDS = {'command', 'protocol', 'browser', 'source', 'document', 'data'}
GENERATED = {'build', 'dist', 'node_modules', '__pycache__', '.git', '.gradle', '.godot'}
SOURCE_SIZE = 32 * 1024 * 1024
ARCHIVE_SIZE = 128 * 1024 * 1024
ARCHIVE_FILES = 10000


def require(condition, error):
    if not condition:
        raise ValueError(error)


def safe_parts(raw):
    require(type(raw) is str and raw and len(raw) <= 512 and
            not re.search(r'[\x00-\x1f\x7f\\:]', raw), f'bad relative path: {raw!r}')
    parts = raw.split('/')
    require(not any(p in {'', '.', '..'} or p in GENERATED for p in parts), f'bad relative path: {raw}')
    return parts


def fs_path(root, raw, directory=False):
    path = root
    for part in safe_parts(raw):
        path = path / part
        require(not path.is_symlink(), f'symlink in layout: {raw}')
    if directory:
        require(path.is_dir(), f'missing real namespace directory: {raw}')
    else:
        require(path.is_file(), f'missing real regular file: {raw}')
        size = path.stat().st_size
        require(0 < size <= SOURCE_SIZE, f'empty or huge source file: {raw}')
    return path


def json_file(root, raw):
    path = fs_path(root, raw)
    def unique(pairs):
        out = {}
        for name, value in pairs:
            require(name not in out, f'{raw}: duplicate JSON key {name!r}')
            out[name] = value
        return out
    def invalid_number(value):
        raise ValueError(f'{raw}: invalid number {value!r}')
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique, parse_constant=invalid_number)


def required_layout(root):
    specification = fs_path(root, 'MOSSRAIL_SPECIFICATION.md').read_text(encoding='utf-8')
    section = re.findall(r'^## 70\. [^\n]+\n(.*?)(?=^## \d+\. |\Z)', specification, re.M | re.S)
    require(len(section) == 1, 'expected exactly one numbered §70 in the official specification')
    tree = re.findall(r'^\x60\x60\x60text\n(.*?)^\x60\x60\x60\s*$', section[0], re.M | re.S)
    require(len(tree) == 1, 'expected one fenced repository tree in §70')
    root_item, *children = tree[0].strip().splitlines()
    require(root_item == 'mossrail/' and children, '§70 repository tree root mismatch')
    docs, dirs = set(), set()
    for child in children:
        found = re.fullmatch(r'[├└]──\s+(\S+)(?:\s+#.*)?', child)
        require(found is not None, f'unrecognized §70 tree entry: {child}')
        token = found.group(1)
        is_dir = token.endswith('/')
        name = token.rstrip('/')
        require(len(safe_parts(name)) == 1 and name not in docs | dirs,
                f'duplicate or non-top-level entry in §70: {token}')
        (dirs if is_dir else docs).add(name)
    require(docs and dirs, '§70 must declare both documents and namespaces')
    return docs, dirs


def meaningful(root, raw, namespace):
    path = fs_path(root, raw)
    suffix = path.suffix.lower()
    if path.name in {'module.json', 'engine.layout.json'}:
        return False  # declarations cannot be their own implementation proof
    if namespace == 'docs' and suffix in DOC_SUFFIX:
        return bool(path.read_text(encoding='utf-8').strip())
    if namespace in DATA_NAMESPACES and suffix in DATA_SUFFIX:
        if suffix == '.json':
            record = json_file(root, raw)
            return type(record) in (dict, list) and bool(record)
        return bool(path.read_text(encoding='utf-8').strip())
    if suffix not in SOURCE_SUFFIX and path.name not in {'mossrail', 'Makefile'}:
        return False
    source = path.read_text(encoding='utf-8')
    if suffix == '.py':
        return any(not (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant))
                   for statement in ast.parse(source, filename=raw).body)
    if suffix in {'.html', '.css', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.c', '.h',
                  '.cc', '.cpp', '.hpp', '.hh', '.rs'}:
        source = re.sub(r'/\*.*?\*/|<!--.*?-->', '', source, flags=re.S)
    return any(line.strip() and not line.lstrip().startswith(('//', '# ', '#!', '-- '))
               for line in source.splitlines())


def check_layout(root):
    required_docs, required_namespaces = required_layout(root)
    for raw in sorted(required_docs):
        doc = fs_path(root, raw)
        require(doc.read_text(encoding='utf-8').strip(), f'blank required document: {raw}')
    for ns in sorted(required_namespaces):
        fs_path(root, ns, directory=True)
    docs = fs_path(root, 'docs/ENGINE-LAYOUT.md').read_text(encoding='utf-8')
    require('engine.layout.json' in docs, 'layout guide must disclose the machine-readable catalog')
    catalog = json_file(root, 'engine.layout.json')
    require(type(catalog) is dict and catalog.get('schema') == 'mossrail.engine-layout/v1' and
            type(catalog.get('modules')) is list, 'invalid engine.layout.json schema')
    rows = {}
    references = set()
    reserved_namespaces = []
    for row in catalog['modules']:
        require(type(row) is dict and {'namespace', 'paths'} <= row.keys() <=
                {'namespace', 'paths', 'descriptor'}, 'unexpected engine layout module fields')
        ns, paths = row['namespace'], row['paths']
        require(type(ns) is str and ns in required_namespaces and ns not in rows,
                f'unknown or duplicate layout namespace: {ns!r}')
        require(type(paths) is list and paths and all(type(p) is str for p in paths) and
                len(set(paths)) == len(paths), f'empty or duplicate source paths: {ns}')
        local_entries = [p for p in fs_path(root, ns, directory=True).iterdir()
                         if not p.name.startswith('.') and p.name not in GENERATED]
        require(local_entries, f'empty namespace directory: {ns}')
        descriptor = row.get('descriptor')
        reserved = False
        if 'descriptor' in row:
            require(descriptor == f'{ns}/module.json', f'descriptor must live within namespace: {ns}')
            declared = json_file(root, descriptor)
            require(type(declared) is dict and set(declared) == {'namespace', 'maturity', 'paths', 'entrypoints', 'limits'}
                    and declared['namespace'] == ns and declared['paths'] == paths,
                    f'namespace descriptor and catalog disagree: {ns}')
            require(type(declared['maturity']) is str and declared['maturity'] in MATURITY,
                    f'unknown descriptor maturity: {ns}')
            require(type(declared['limits']) is list and declared['limits'] and
                    all(type(limit) is str and limit.strip() for limit in declared['limits']),
                    f'missing explicit namespace limits: {ns}')
            reserved = declared['maturity'] == 'reserved'
            entries = declared['entrypoints']
            require(type(entries) is list and entries, f'missing descriptor entrypoints: {ns}')
            for entry in entries:
                require(type(entry) is dict and set(entry) == {'path', 'kind', 'usage'} and
                        type(entry['path']) is str and entry['path'] in paths and
                        type(entry['kind']) is str and entry['kind'] in ENTRY_KINDS and
                        type(entry['usage']) is str and entry['usage'].strip(),
                        f'invalid descriptor entrypoint: {ns}')
                if reserved:
                    require(entry['kind'] in {'document', 'data'},
                            f'reserved namespace cannot claim an executable entrypoint: {ns}')
        else:
            # An unmapped namespace must contain at least one listed artifact
            # itself; otherwise the folder could be an unrelated placeholder.
            require(any(raw.startswith(ns + '/') for raw in paths),
                    f'{ns} has no in-tree source and no forwarding descriptor')
        for raw in paths:
            fs_path(root, raw)  # validate all paths, including auxiliary material
        if reserved:
            reserved_namespaces.append(ns)
            # A reserved boundary documents concrete limitations instead of
            # manufacturing an implementation to fill a physical directory.
            require(any(raw != 'MOSSRAIL_SPECIFICATION.md' and meaningful(root, raw, 'docs')
                        for raw in paths), f'reserved namespace needs documentation beyond the tree: {ns}')
        else:
            require(any(meaningful(root, raw, ns) for raw in paths), f'no substantive artifact tracked: {ns}')
        rows[ns] = paths
        references.update(paths)
    require(rows.keys() == required_namespaces, f'uncatalogued §70 namespaces: {sorted(required_namespaces - rows.keys())}')
    return {'documents': len(required_docs), 'namespaces': len(rows), 'unique_catalog_files': len(references),
            'reserved_namespaces': sorted(reserved_namespaces),
            'catalog_sha256': hashlib.sha256((root / 'engine.layout.json').read_bytes()).hexdigest()}


def extract_archive(archive_path, target):
    """Extract only safe regular members in a single source-release root."""
    top = None
    paths = set()
    total = 0
    with tarfile.open(archive_path, 'r:*') as archive:
        for member in archive:
            name = member.name
            # tarfile normally strips the final slash on read; accept it only
            # on a directory record, not to normalize arbitrary input paths.
            parts = safe_parts(name.removesuffix('/') if member.isdir() else name)
            if top is None:
                top = parts[0]
            require(parts[0] == top and (len(parts) > 1 or member.isdir()), 'archive must have a single root')
            require(member.isdir() or member.isreg(), f'unsafe archive member: {name}')
            require(name not in paths and len(paths) < ARCHIVE_FILES, f'duplicate or too many entries: {name}')
            require(0 <= member.size <= SOURCE_SIZE and total + member.size <= ARCHIVE_SIZE,
                    f'archive exceeds extraction budget: {name}')
            paths.add(name)
            total += member.size
            destination = target.joinpath(*parts)
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, destination.open('xb') as sink:
                    shutil.copyfileobj(source, sink, length=1024 * 1024)
    require(top is not None, 'empty archive')
    return target / top


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--workspace', type=Path, help='Check an existing checkout or extracted source release')
    inputs.add_argument('--archive', type=Path, help='Extract and check an existing source archive safely')
    inputs.add_argument('--source-release', action='store_true',
                        help='Build and separately check an extracted source release of this checkout')
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix='mossrail-layout-') as temp:
            temp = Path(temp)
            if args.source_release:
                expected = check_layout(ROOT)
                release = temp / 'source.tar.gz'
                subprocess.run([sys.executable, ROOT / 'tools/source_release.py', release],
                               check=True, capture_output=True, timeout=90)
                report = check_layout(extract_archive(release, temp / 'unpack'))
                require(report == expected, 'source release layout differs from checkout')
                scope = 'source_release_extracted'
            elif args.archive:
                report = check_layout(extract_archive(args.archive, temp / 'unpack'))
                scope = 'archive_extracted'
            else:
                report = check_layout(args.workspace.resolve() if args.workspace else ROOT)
                scope = 'workspace'
    except (OSError, ValueError, SyntaxError, tarfile.TarError, subprocess.SubprocessError) as error:
        print(f'engine-layout: {error}', file=sys.stderr)
        return 1
    print(json.dumps({'section': 70, 'scope': scope, **report, 'subsystems_certified': False}, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
