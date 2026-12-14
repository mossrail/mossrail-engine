"""Emit data-derived, offline Bash/Zsh completion for Mossrail."""
import os
from pathlib import Path
import re
import shlex

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, decode


CODE = "MR_CLI_COMPLETION"
SCHEMA = "mossrail.agent-cli-reference/v1"
LIMIT = 2 * 1024 * 1024
WORD = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,95}\Z")
FLAG = re.compile(r"--?[A-Za-z][A-Za-z0-9-]{0,95}\Z")
VALUE = re.compile(r"(?<![\w-])(--?[A-Za-z][A-Za-z0-9-]*)[ \t]+([A-Z][A-Z0-9_]*)(?![A-Za-z0-9_-])")

# These current command contexts remain available before doc regeneration.
CURRENT = {
    (): ({"tool", "batch", "completion"}, {"--version"}, set()),
    ("tool",): ({"list", "schema", "run"}, {"-h", "--help"}, set()),
    ("tool", "list"): (set(), {"-h", "--help"}, set()),
    ("tool", "schema"): (set(), {"-h", "--help"}, set()),
    ("tool", "run"): (set(), {"-h", "--help", "--request"}, {"--request"}),
    ("batch",): (set(), {"-h", "--help", "--plan", "--dry-run", "--apply", "--timeout-ms",
                           "--cancel-file", "--format", "--quiet", "--verbose"},
                 {"--plan", "--timeout-ms", "--cancel-file", "--format"}),
    ("completion",): ({"bash", "zsh"}, {"-h", "--help"}, set()),
}


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def word(value, pattern=WORD):
    return type(value) is str and pattern.fullmatch(value) is not None


def reference(path):
    try:
        destination = Path(os.path.abspath(path))
        with project_root(destination.parent) as root, file_fd(root, destination.name) as (fd, info):
            need(0 < info.st_size <= LIMIT, "CLI reference exceeds its byte budget.")
            with os.fdopen(os.dup(fd), "rb") as stream:
                raw = stream.read(LIMIT + 1)
            need(len(raw) == info.st_size, "CLI reference changed while reading.")
        document = decode(raw)
    except (Fault, InventoryError, OSError, TypeError, ValueError):
        raise Fault(CODE, "Cannot read the bounded, trusted CLI reference.") from None
    need(type(document) is dict and document.get("schema") == SCHEMA
         and type(document.get("agent")) is list and 1 <= len(document["agent"]) <= 512,
         "Expected a supported CLI reference.")
    contexts = {}
    for row in document["agent"]:
        need(type(row) is dict and {"path", "options", "subcommands"} <= row.keys(),
             "CLI reference context is incomplete.")
        names, flags, children = (row[key] for key in ("path", "options", "subcommands"))
        need(type(names) is list and len(names) <= 8 and all(word(name) for name in names)
             and type(flags) is list and len(flags) <= 128 and all(word(flag, FLAG) for flag in flags)
             and type(children) is list and len(children) <= 128 and all(word(child) for child in children),
             "CLI reference contains unsupported shell tokens.")
        usage = row.get("usage", "")
        need(type(usage) is str and len(usage) <= 16_384, "CLI reference usage exceeds its budget.")
        key = tuple(names)
        need(key not in contexts, "Duplicate CLI reference command path.")
        values = {flag for flag, _ in VALUE.findall(usage) if flag in flags}
        contexts[key] = (set(children), set(flags), values)
    need(() in contexts, "CLI reference must include its root command.")
    return contexts


def context_code(name, cases, *, lines=False):
    rows = [name + '() {', '  case "$1" in']
    for label, candidates in sorted(cases.items()):
        if not candidates:
            continue
        pattern = shlex.quote(" ".join(label))
        if lines:
            rows.append("    " + pattern + ") printf '%s\\n' " +
                        " ".join(shlex.quote(token) for token in sorted(candidates)) + " ;;")
        else:
            rows.append("    " + pattern + ") printf '%s' " +
                        shlex.quote(" ".join(sorted(candidates))) + " ;;")
    rows.extend(("  esac", "}"))
    return "\n".join(rows)


CORE = r'''
_mossrail_completion_candidates() {
  local _ms_prefix="$1" _ms_ctx='' _ms_word _ms_values _ms_children _ms_candidate
  local _ms_skip=0 _ms_options=1 _ms_waiting='' _ms_tool_name=0
  shift
  for _ms_word in "$@"; do
    if [ "$_ms_skip" = 1 ]; then
      _ms_skip=0
      continue
    fi
    if [ "$_ms_options" = 1 ]; then
      case "$_ms_word" in
        --) _ms_options=0; continue ;;
        -*=*) continue ;;
        -*) _ms_values=$(_mossrail_completion_value_flags "$_ms_ctx")
            case " $_ms_values " in *" $_ms_word "*) _ms_skip=1; _ms_waiting="$_ms_word" ;; esac
            continue ;;
      esac
    fi
    if [ -n "$_ms_word" ]; then
      case "$_ms_ctx" in 'tool run'|'tool schema') _ms_tool_name=1 ;; esac
      _ms_children=$(_mossrail_completion_children "$_ms_ctx")
      case " $_ms_children " in
        *" $_ms_word "*) _ms_ctx="${_ms_ctx:+$_ms_ctx }$_ms_word" ;;
      esac
    fi
  done
  if [ "$_ms_skip" = 1 ]; then
    if [ "$_ms_ctx" = batch ] && [ "$_ms_waiting" = --format ]; then
      for _ms_candidate in json jsonl text; do
        case "$_ms_candidate" in "$_ms_prefix"*) printf '%s\n' "$_ms_candidate" ;; esac
      done
    fi
    return 0
  fi
  while IFS= read -r _ms_candidate; do
    if [ -z "$_ms_candidate" ]; then continue; fi
    if [ "$_ms_options" = 0 ]; then
      case "$_ms_candidate" in -*) continue ;; esac
    fi
    if [ "$_ms_tool_name" = 1 ]; then
      case "$_ms_candidate" in -*) ;; *) continue ;; esac
    fi
    case "$_ms_candidate" in "$_ms_prefix"*) printf '%s\n' "$_ms_candidate" ;; esac
  done <<MOSSRAIL_CANDIDATES
$(_mossrail_completion_words "$_ms_ctx")
MOSSRAIL_CANDIDATES
}
'''

BASH = r'''
_mossrail_completion() {
  local _ms_i _ms_item
  local -a _ms_prior
  _ms_prior=()
  COMPREPLY=()
  for ((_ms_i=1; _ms_i<COMP_CWORD; ++_ms_i)); do
    _ms_prior+=("${COMP_WORDS[_ms_i]}")
  done
  while IFS= read -r _ms_item; do
    COMPREPLY+=("$_ms_item")
  done < <(_mossrail_completion_candidates "${COMP_WORDS[COMP_CWORD]-}" "${_ms_prior[@]}")
}
complete -F _mossrail_completion mossrail ./mossrail
'''

ZSH = r'''
_mossrail_completion() {
  local _ms_i _ms_item
  local -a _ms_prior _ms_result
  _ms_prior=()
  _ms_result=()
  for ((_ms_i=2; _ms_i<CURRENT; ++_ms_i)); do
    _ms_prior+=("${words[_ms_i]}")
  done
  while IFS= read -r _ms_item; do
    _ms_result+=("$_ms_item")
  done < <(_mossrail_completion_candidates "${PREFIX-${words[CURRENT]}}" "${_ms_prior[@]}")
  if (( ${#_ms_result} )); then compadd -- "${_ms_result[@]}"; fi
}
if (( $+functions[compdef] )); then compdef _mossrail_completion mossrail; fi
'''


def complete(shell, reference_path, tools=()):
    """Return a static completion script; sourcing does not call Mossrail."""
    need(shell in ("bash", "zsh"), "Only bash and zsh completion are supported.")
    need(type(tools) in (list, tuple) and len(tools) <= 256 and all(word(name) for name in tools),
         "Tool descriptors must be bounded literal names.")
    contexts = reference(reference_path)
    for key, (children, flags, values) in CURRENT.items():
        old_children, old_flags, old_values = contexts.setdefault(key, (set(), set(), set()))
        old_children.update(children)
        old_flags.update(flags)
        old_values.update(values)
    for key in tuple(contexts):
        for depth in range(len(key)):
            contexts.setdefault(key[:depth], (set(), set(), set()))[0].add(key[depth])
    children = {key: spec[0] for key, spec in contexts.items()}
    flags = {key: spec[2] for key, spec in contexts.items()}
    candidates = {key: spec[0] | spec[1] for key, spec in contexts.items()}
    for key in (("tool", "run"), ("tool", "schema")):
        if key in candidates:
            candidates[key].update(tools)
    return "\n".join((
        "# Mossrail offline completion; source in an initialized " + shell + " shell.",
        context_code("_mossrail_completion_children", children),
        context_code("_mossrail_completion_value_flags", flags),
        context_code("_mossrail_completion_words", candidates, lines=True),
        CORE, BASH if shell == "bash" else ZSH,
    ))
