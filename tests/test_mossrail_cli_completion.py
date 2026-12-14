#!/usr/bin/env python3
"""Source emitted offline completion in actual Bash/Zsh and verify contexts."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mossrail_cli_completion import complete
from mossrail_document import Fault


REGISTRY = ("scene.inspect", "scene.apply", "npc.plan")
REFERENCE = ROOT / "docs/generated/CLI-REFERENCE.json"
DRIVERS = {
    "bash": '''
source "$1"
shift
COMP_WORDS=(mossrail "$@")
COMP_CWORD=$(("${#COMP_WORDS[@]}" - 1))
_mossrail_completion
if [ "${#COMPREPLY[@]}" -gt 0 ]; then printf "%s\\n" "${COMPREPLY[@]}"; fi
''',
    "zsh": '''
function compadd {
  [ "$1" = -- ] && shift
  printf '%s\\n' "$@"
}
source "$1"
shift
words=(mossrail "$@")
CURRENT=${#words[@]}
PREFIX=${words[CURRENT]}
_mossrail_completion
''',
}


class CompletionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="mossrail-completion-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.marker = self.root / "executed"
        self.fake = self.root / "mossrail"
        self.fake.write_text('#!/bin/sh\nprintf called > "$MOSSRAIL_COMPLETION_TEST_MARKER"\nexit 37\n')
        self.fake.chmod(0o700)

    def get(self, shell, *command_words, reference=REFERENCE):
        script = self.root / ("mossrail." + shell)
        script.write_text(complete(shell, reference, REGISTRY), encoding="utf-8")
        args = ["--noprofile", "--norc"] if shell == "bash" else ["-f"]
        parsed = subprocess.run([shell, *args, "-n", str(script)], capture_output=True, timeout=10)
        self.assertEqual((parsed.returncode, parsed.stderr), (0, b""))
        env = {**os.environ, "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
               "MOSSRAIL_COMPLETION_TEST_MARKER": str(self.marker)}
        actual = subprocess.run([shell, *args, "-c", DRIVERS[shell], "completion-test", str(script),
                                 *command_words], capture_output=True, env=env, timeout=10)
        self.assertEqual((actual.returncode, actual.stderr), (0, b""), actual)
        self.assertFalse(self.marker.exists(), "Completion called the executable on PATH.")
        return actual.stdout.decode().splitlines()

    def verify_shell(self, shell):
        self.assertIn("context", self.get(shell, "con"))
        self.assertEqual(self.get(shell, "--workspace", "batch", "context", "gat"), ["gather"])
        self.assertEqual(self.get(shell, "--workspace=batch", "col"), ["collab"])
        self.assertIn("--plan", self.get(shell, "context", "gather", "--pl"))
        self.assertEqual(self.get(shell, "tool", "sc"), ["schema"])
        self.assertEqual(self.get(shell, "tool", "schema", "scene."), ["scene.apply", "scene.inspect"])
        self.assertEqual(self.get(shell, "tool", "run", "scene.inspect", "--req"), ["--request"])
        self.assertEqual(self.get(shell, "tool", "run", "scene.inspect", "--request", ""), [])
        self.assertEqual(self.get(shell, "batch", "--format", "j"), ["json", "jsonl"])
        self.assertEqual(self.get(shell, "completion", "z"), ["zsh"])

    @unittest.skipUnless(shutil.which("bash"), "Bash is not installed")
    def test_bash_sourced_completion_and_real_contexts(self):
        self.verify_shell("bash")

    @unittest.skipUnless(shutil.which("zsh"), "Zsh is not installed")
    def test_zsh_sourced_completion_and_real_contexts(self):
        self.verify_shell("zsh")

    def test_new_commands_merge_into_stale_reference(self):
        old = self.root / "old.json"
        old.write_text(json.dumps({"schema": "mossrail.agent-cli-reference/v1",
            "agent": [{"path": [], "options": [], "subcommands": ["inspect"]}]}))
        script = complete("bash", old, REGISTRY)
        self.assertIn("tool", script)
        self.assertIn("completion", script)
        self.assertIn("--cancel-file", script)
        if shutil.which("bash"):
            self.assertEqual(self.get("bash", "tool", "run", "np", reference=old), ["npc.plan"])
            self.assertEqual(self.get("bash", "batch", "--for", reference=old), ["--format"])

    def test_reject_malformed_reference_or_nonliteral_descriptor(self):
        old = self.root / "bad.json"
        old.write_text(json.dumps({"schema": "mossrail.agent-cli-reference/v1",
            "agent": [{"path": [], "options": ["--spaces not valid"], "subcommands": []}]}))
        for shell, doc, tools in (("fish", REFERENCE, REGISTRY), ("bash", old, REGISTRY),
                                  ("zsh", REFERENCE, ("bad descriptor",))):
            with self.assertRaises(Fault) as denied:
                complete(shell, doc, tools)
            self.assertEqual(denied.exception.data["code"], "MR_CLI_COMPLETION")


if __name__ == "__main__":
    unittest.main()
