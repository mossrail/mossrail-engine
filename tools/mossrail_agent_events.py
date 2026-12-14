"""Bounded cooperative polling events for the local Mossrail SDK."""
import math
import re
from threading import Event
import time

from mossrail_document import Fault, address


CODE = "MR_SDK_EVENTS"
REVISION = re.compile(r"[0-9a-f]{64}\Z")
FIELDS = {"schema", "path", "after_revision", "revision", "changed"}


def require(ok, message):
    if not ok:
        raise Fault(CODE, message)


def revision(value):
    return type(value) is str and REVISION.fullmatch(value) is not None


def watch(client, path, after_revision, *, poll_ms=100, cancel=None, max_events=16, timeout=2):
    """Yield only genuine changed receipts from the scene.watch endpoint.

    The deadline is for this whole iteration. Each server long poll is
    shorter than the SDK call timeout to leave a response/transport margin.
    Cancellation is cooperative before and after calls; it does not abort
    an in-flight request. Quiet polls are not events. Snapshots coalesce:
    multiple writes between observations (including an ABA to the same
    digest) may not be distinguishable. This is not a journal subscription.
    """
    require(callable(getattr(client, "call", None)), "Expected an existing local Mossrail client.")
    try:
        address(path)
    except Fault:
        raise Fault(CODE, "Expected a valid workspace-relative watch path.") from None
    require(revision(after_revision), "Expected the complete lowercase revision to watch.")
    require(type(poll_ms) is int and 1 <= poll_ms <= 5000, "Poll interval must be 1–5000 ms.")
    require(type(max_events) is int and 1 <= max_events <= 128, "Watch event limit must be 1–128.")
    require(type(timeout) in (int, float) and 0 < timeout <= 60 and math.isfinite(timeout),
            "Watch deadline must be greater than zero and at most 60 seconds.")
    require(cancel is None or isinstance(cancel, Event), "Expected a threading.Event cancellation token.")

    deadline = time.monotonic() + timeout
    interval = poll_ms / 1000
    margin = min(.200, max(.050, timeout / 5))
    current = after_revision
    delivered = 0

    def stopped():
        return cancel is not None and cancel.is_set()

    def sleep(duration):
        if duration > 0:
            if cancel is not None:
                cancel.wait(duration)
            else:
                time.sleep(duration)

    while delivered < max_events and not stopped():
        begin = time.monotonic()
        remaining = deadline - begin
        if remaining <= margin:
            sleep(remaining)
            return
        call_timeout = min(remaining, interval + margin)
        wait_ms = min(poll_ms, max(0, int((call_timeout - margin) * 1000)))
        observed = client.call("scene.watch", {"path": path, "after_revision": current, "timeout_ms": wait_ms},
                               timeout=call_timeout)
        if stopped() or time.monotonic() >= deadline:
            return
        require(type(observed) is dict and observed.keys() == FIELDS
                and type(observed["schema"]) is int and observed["schema"] == 1
                and observed["path"] == path and observed["after_revision"] == current
                and revision(observed["revision"]) and type(observed["changed"]) is bool
                and observed["changed"] == (observed["revision"] != current),
                "scene.watch returned an inconsistent observation.")
        if observed["changed"]:
            current = observed["revision"]
            delivered += 1
            yield dict(observed)
        else:
            # A server may return an unchanged observation immediately;
            # resist busy looping even in that case.
            sleep(min(deadline, begin + interval) - time.monotonic())
