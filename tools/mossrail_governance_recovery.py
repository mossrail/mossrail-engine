"""Read-only review of the exact snapshot eligible for local scene recovery."""

import os
import unicodedata

from mossrail_document import TX, actor_label, fail, require_rev, revision, sha
from mossrail_scene_audit import diff, digest, journal_rows, projection, verified_snapshot

SCHEMA = "mossrail.governance-recovery-review/v1"
FIELDS = ("parent", "local", "world", "collider2d", "collider2d_world",
          "sprite_digest", "track_digest", "other_digest")


def run(root, spec):
    if type(spec) is not dict or spec.keys() != {"path", "expected_revision", "transaction", "actor", "reviewer"}:
        fail("MR_RECOVERY_SPEC", "Expected an exact scene recovery review request.")
    path, tx = spec["path"], spec["transaction"]
    if type(tx) is not str or TX.fullmatch(tx) is None:
        fail("MR_TRANSACTION", "Expected an exact scene transaction ID.")
    actor, reviewer = actor_label(spec["actor"]), actor_label(spec["reviewer"])
    label_key = lambda value: unicodedata.normalize("NFKC", value.strip()).casefold()
    if not label_key(actor) or not label_key(reviewer) or label_key(actor) == label_key(reviewer):
        fail("MR_RECOVERY_ROLES", "Requester and reviewer labels must differ.")
    expected = revision(spec["expected_revision"])
    try:
        with root.read_journal(path) as folder:
            if "pending.json" in os.listdir(folder):
                fail("MR_JOURNAL_PENDING", "An authorized operator must reconcile the pending receipt before review.")
            head, _ = root.read(path)
            require_rev(expected, sha(head))
            receipts, gaps, used = journal_rows(folder, path, True)
            if gaps:
                fail("MR_RECOVERY_CONTINUITY", "Journal continuity is broken; exact rollback is blocked.", gaps=len(gaps))
            if not receipts or receipts[-1]["transaction"] != tx or receipts[-1]["after"] != expected:
                fail("MR_REVERT_CONFLICT", "Only the requested transaction at the exact live journal tip can be reviewed.")
            tip = receipts[-1]
            restored = verified_snapshot(folder, tip)
            before_graph = projection(*root._graph(head))
            restored_graph = projection(*root._graph(restored))
            require_rev(expected, sha(root.read(path)[0]))
        require_rev(expected, sha(root.read(path)[0]))
    except FileNotFoundError:
        fail("MR_RECOVERY_MISSING", "Scene or retained journal history unavailable.")

    report = diff(before_graph, restored_graph, None, "", FIELDS, 12, 0)
    # No raw node payload or snapshot bytes, just exact digests and selected semantic effects.
    content = {"schema": SCHEMA, "path": path, "transaction": tx, "current_revision": expected,
               "restored_revision": tip["before"], "restored_bytes": len(restored), "actor": actor,
               "reviewer": reviewer, "recorded_actor": tip["actor"], "verified_snapshots": len(receipts),
               "verified_snapshot_bytes": used, "effects": report, "mutated": False,
               "authenticated": False, "authorizes_restoration": False}
    return {**content, "review_sha256": digest(content)}
