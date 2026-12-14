"""Bounded FIFO save worker for the local CAS persistence store."""
from collections import deque
from concurrent.futures import Future
from threading import Condition, Thread, current_thread

from mossrail_save_model import SaveFault, state


MAX_PENDING = 32


class SaveFuture(Future):
    """Future with immutable request metadata; result is the Store receipt."""

    def __init__(self, sequence, autosave):
        super().__init__()
        self._sequence = sequence
        self._autosave_label = autosave

    @property
    def sequence(self):
        return self._sequence

    @property
    def autosave(self):
        return self._autosave_label


class SaveQueue:
    """Single explicit-lifecycle worker; no queued request is coalesced.

    Capacity counts waiting and in-flight work. A queued Future cancelled
    by its caller is skipped when drained, but reserves space until then.
    Synchronous snapshot validation does not touch the database. Commits,
    including their CAS failures, are isolated to the worker and Future.
    """

    def __init__(self, store, max_pending=8):
        if type(max_pending) is not int or not 1 <= max_pending <= MAX_PENDING:
            raise SaveFault("MR_SAVE_QUEUE_CONFIG", "Save queue capacity must be 1–32.")
        if not callable(getattr(store, "commit", None)):
            raise SaveFault("MR_SAVE_QUEUE_CONFIG", "Expected a local persistence store.")
        self._store = store
        self._capacity = max_pending
        self._waiting = deque()
        self._ready = Condition()
        self._pending = 0
        self._next = 1
        self._closed = False
        self._worker = Thread(target=self._work, name="mossrail-save-worker", daemon=False)
        self._worker.start()

    def submit(self, scope, owner, slot, raw, expected, autosave=False):
        """Snapshot and enqueue a CAS write; backpressure raises without queuing."""
        if type(autosave) is not bool:
            raise SaveFault("MR_SAVE_QUEUE_CONFIG", "Autosave marker must be boolean.")
        with self._ready:
            if self._closed:
                raise SaveFault("MR_SAVE_QUEUE_CLOSED", "Save queue is closed.")
            if self._pending >= self._capacity:
                raise SaveFault("MR_SAVE_QUEUE_FULL", "Save queue is busy; retry after pending work finishes.")
            # Canonical validation applies model limits and removes every
            # reference to the caller's nested containers before returning.
            snapshot = state(raw)
            future = SaveFuture(self._next, autosave)
            self._next += 1
            self._waiting.append((future, scope, owner, slot, snapshot, expected))
            self._pending += 1
            self._ready.notify()
            return future

    def _work(self):
        while True:
            with self._ready:
                self._ready.wait_for(lambda: self._waiting or self._closed)
                if not self._waiting:
                    return
                future, scope, owner, slot, snapshot, expected = self._waiting.popleft()
            if not future.set_running_or_notify_cancel():
                with self._ready:
                    self._pending -= 1
                continue
            failure = None
            try:
                result = self._store.commit(scope, owner, slot, snapshot, expected=expected)
            except BaseException as error:
                failure = error
            with self._ready:
                self._pending -= 1
            if failure is None:
                future.set_result(result)
            else:
                future.set_exception(failure)

    def close(self):
        """Stop admission and drain submitted work before returning."""
        with self._ready:
            self._closed = True
            self._ready.notify_all()
        # A callback invoked by a Future on this worker may request closure.
        # In that case the thread drains when the callback returns.
        if current_thread() is not self._worker:
            self._worker.join()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
