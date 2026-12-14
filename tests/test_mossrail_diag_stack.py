#!/usr/bin/env python3
"""Safe local loopback and Python exception diagnostics."""
import errno
import json
from pathlib import Path
import socket
import sys
import traceback
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_diag_stack import convert
from mossrail_document import Fault


class DiagnosticTest(unittest.TestCase):
    def test_actual_connection_refused_without_uncontrolled_network(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as endpoint:
            endpoint.bind(("127.0.0.1", 0))
            # Held by this fixture, not listening. No guesses or scanning.
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as caller:
                caller.settimeout(1)
                with self.assertRaises(ConnectionRefusedError) as refused:
                    caller.connect(endpoint.getsockname())
        self.assertEqual(refused.exception.errno, errno.ECONNREFUSED)
        result = convert("network", '{"phase":"connect","code":"refused","retryable":false}')
        self.assertEqual(result["code"], "MR_NETWORK_REFUSED")
        self.assertEqual(result["cause"], {"phase": "connect", "code": "refused", "retryable": False})
        self.assertNotIn("127.0.0.1", json.dumps(result))
        self.assertEqual(len(result["suggested_actions"]), 1)

    def test_internal_protocol_mismatch_and_bounded_network_advice(self):
        term = "test-only-internal-protocol-marker"
        result = convert("network", '{"phase":"handshake","code":"protocol","retryable":true}')
        self.assertEqual(result["code"], "MR_NETWORK_PROTOCOL")
        self.assertIn("safe to repeat", " ".join(result["suggested_actions"]))
        for raw in ('{"phase":"scan","code":"timeout","retryable":true}',
                    '{"phase":"read","code":"UNKNOWN","retryable":true}',
                    '{"phase":"read","code":"reset","retryable":1}',
                    '{"phase":"read","code":"reset","retryable":true,"message":"' + term + '"}',
                    '{"phase":"write","phase":"read","code":"closed","retryable":false}'):
            with self.assertRaises(Fault) as invalid:
                convert("network", raw)
            self.assertEqual(invalid.exception.data["code"], "MR_DIAGNOSTICS_SCHEMA")
            self.assertNotIn(term, str(invalid.exception.data))

    def test_actual_python_stack_preserves_safe_last_frames_and_not_raw_text(self):
        private = "PRIVATE_FIXTURE_SENTINEL"
        try:
            exec(compile('def work():\n    raise ValueError("'+private+'")\nwork()\n',
                         "/absolute/" + private + "/worker.py", "exec"), {})
        except ValueError:
            text = traceback.format_exc()
        self.assertIn(private, text)
        result = convert("stack", text)
        self.assertEqual(result["code"], "MR_PYTHON_TRACEBACK")
        self.assertEqual(result["cause"], "ValueError")
        self.assertEqual(result["location"], {"file": "worker.py", "line": 2, "function": "work"})
        self.assertEqual(result["stack"][-1], result["location"])
        self.assertNotIn(private, json.dumps(result))
        self.assertNotIn("/absolute/", json.dumps(result))

    def test_last_eight_and_fault_on_absent_or_excessive_source(self):
        document = "Traceback (most recent call last):\n" + "\n".join(
            f'  File "C:\\source\\z{i}.py", line {i + 1}, in handler' for i in range(12)
        ) + "\nUnexpectedClass: concealed test text"
        result = convert("stack", document)
        self.assertEqual([row["file"] for row in result["stack"]], [f"z{i}.py" for i in range(4, 12)])
        self.assertEqual(result["cause"], "Exception")
        self.assertNotIn("concealed", str(result))
        for domain, raw in (("stack", "not a traceback"), ("stack", "x" * (65536 + 1)),
                            ("network", ""), ("unknown", "{}"), ("stack", "\ud800")):
            with self.assertRaises(Fault) as denied:
                convert(domain, raw)
            self.assertEqual(denied.exception.data["code"], "MR_DIAGNOSTICS_SCHEMA")


if __name__ == "__main__":
    unittest.main()
