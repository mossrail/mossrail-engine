#!/usr/bin/env python3
"""Defensive validation of trusted collaboration lane configuration."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from mossrail_collab_live_auth import MAX_CONFIG_BYTES, MAX_LANES, SCHEMA, load_lanes
from mossrail_document import Fault


def make_lane(actor, secret):
    return {"actor": actor, "token_sha256": hashlib.sha256(secret.encode("ascii")).hexdigest()}


class LiveLaneTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mossrail-live-lanes-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / "project"
        self.workspace.mkdir()
        self.path = self.root / "authorized-lanes.json"
        self.secrets = [hashlib.sha256(f"test credential {idx}".encode()).hexdigest()
                        for idx in range(MAX_LANES)]
        self.document = {"schema": SCHEMA, "lanes": [
            make_lane(f"editor-{idx}", secret) for idx, secret in enumerate(self.secrets)
        ]}
        self.provision()

    def provision(self, value=None, path=None):
        target = self.path if path is None else path
        data = self.document if value is None else value
        target.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        target.chmod(0o600)

    def config_fault(self, value=None, path=None):
        if value is not None:
            self.provision(value=value, path=path)
        with self.assertRaises(Fault) as rejected:
            load_lanes(self.path if path is None else path, self.workspace)
        self.assertEqual(rejected.exception.data["code"], "MR_LIVE_LANES")
        self.assertEqual(set(rejected.exception.data), {"code", "message", "severity"})
        return rejected.exception

    def test_each_secret_maps_to_exactly_one_actor_without_retaining_tokens(self):
        loaded = load_lanes(self.path, self.workspace)
        for idx, secret in enumerate(self.secrets):
            self.assertEqual(loaded.actor_for(secret), f"editor-{idx}")
            self.assertNotIn(secret, repr(loaded))
            self.assertNotIn(self.document["lanes"][idx]["token_sha256"], repr(loaded))
            # Stored digests themselves are not accepted as bearer secrets.
            with self.assertRaises(Fault):
                loaded.actor_for(self.document["lanes"][idx]["token_sha256"])

    def test_uniform_auth_fault_and_all_lanes_compared(self):
        loaded = load_lanes(self.path, self.workspace)
        expected = None
        invalid = ["", None, {}, False, b"a" * 64, "a" * 63, "a" * 65, "A" * 64, "é" * 64,
                   self.secrets[0] + "\n", "3" * 64]
        for token in invalid:
            with self.subTest(token_type=type(token)):
                with self.assertRaises(Fault) as rejected:
                    loaded.actor_for(token)
                expected = rejected.exception.data if expected is None else expected
                self.assertEqual(rejected.exception.data, expected)
        self.assertEqual(expected["code"], "MR_LIVE_AUTH")
        compare = hmac.compare_digest
        for token, answer in ((self.secrets[0], "editor-0"),
                              (self.secrets[-1], f"editor-{MAX_LANES - 1}"),
                              ("3" * 64, None)):
            with patch("mossrail_collab_live_auth.hmac.compare_digest", wraps=compare) as spy:
                if answer:
                    self.assertEqual(loaded.actor_for(token), answer)
                else:
                    with self.assertRaises(Fault):
                        loaded.actor_for(token)
                self.assertEqual(spy.call_count, MAX_LANES)
                for call in spy.call_args_list:
                    self.assertEqual([len(value) for value in call.args], [32, 32])

    def test_rejects_extra_fields_duplicate_entries_and_invalid_types(self):
        originals = self.document["lanes"]
        cases = [
            {**self.document, "schema": "mossrail.live-lanes/v2"},
            {**self.document, "lanes": originals + [make_lane("extra", "f" * 64)]},
            {**self.document, "lanes": []},
            {**self.document, "lanes": {}},
            {**self.document, "unknown": self.secrets[0]},
            {**self.document, "lanes": [originals[0], {**originals[1], "actor": originals[0]["actor"]}]},
            {**self.document, "lanes": [originals[0], {**originals[1], "token_sha256": originals[0]["token_sha256"]}]},
            {**self.document, "lanes": [{"actor": "editor", "token": self.secrets[0]}]},
            {**self.document, "lanes": [{**originals[0], "actor": ["editor"]}]},
            {**self.document, "lanes": [{**originals[0], "actor": "outside/actor"}]},
            {**self.document, "lanes": [{**originals[0], "token_sha256": "F" * 64}]},
            {**self.document, "lanes": [{**originals[0], "token_sha256": 0}]},
        ]
        for value in cases:
            error = self.config_fault(value)
            self.assertNotIn(self.secrets[0], str(error.data))
            self.assertIsNone(error.__cause__)

    def test_rejects_bad_json_without_leaking_fault_properties(self):
        secret_key = self.secrets[1]
        duplicate = f'{{"{secret_key}": 1, "{secret_key}": 0}}'.encode()
        failure = self.config_fault(duplicate)
        self.assertNotIn(secret_key, str(failure.data))
        self.config_fault(b" " * (MAX_CONFIG_BYTES + 1))
        self.config_fault(b"\xff")
        self.config_fault(b"[" * 5000 + b"]" * 5000)

    def test_config_location_owner_only_nonlink_and_outside_workspace(self):
        self.path.chmod(0o640)
        self.config_fault()
        self.provision()
        in_project = self.workspace / "lanes.json"
        self.provision(path=in_project)
        self.config_fault(path=in_project)
        self.config_fault(path=Path("relative-lanes.json"))
        symlink = self.root / "indirect.json"
        symlink.symlink_to(self.path)
        self.config_fault(path=symlink)
        parent_link = self.root / "project-link"
        parent_link.symlink_to(self.workspace)
        self.config_fault(path=parent_link / in_project.name)
        hardlink = self.root / "alias.json"
        os.link(self.path, hardlink)
        self.config_fault(path=hardlink)
        self.config_fault()

    def test_workspace_itself_must_be_real_directory(self):
        with self.assertRaises(Fault) as missing:
            load_lanes(self.path, self.root / "missing")
        self.assertEqual(missing.exception.data["code"], "MR_LIVE_LANES")
        with self.assertRaises(Fault):
            load_lanes(self.path, self.path)


if __name__ == "__main__":
    unittest.main()
