"""Fixed cumulative limits for one serial managed stdio session."""
from contextlib import contextmanager

from mossrail_document import Fault

MAX_FRAMES = 128
MAX_INPUT = 16 * 1024 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
MAX_NATIVE_ATTEMPTS = 32

_MESSAGES = {
    "MR_BUDGET_FRAMES": "Managed session frame budget exceeded.",
    "MR_BUDGET_INPUT": "Managed session input byte budget exceeded.",
    "MR_BUDGET_OUTPUT": "Managed session output byte budget exceeded.",
    "MR_BUDGET_NATIVE_CALLS": "Managed session native attempt budget exceeded.",
}


class ManagedBudget:
    """Count wire bytes and attempts before their relevant operation.

    The owner must pass wire lengths, including any frame separator, before
    decoding/sending. A terminal transport diagnostic is the loop owner's
    responsibility. An exhausted or busy native attempt only denies that call.
    """
    __slots__ = ("_slots", "_frames", "_input", "_output", "_native", "_terminal")

    def __init__(self, slots):
        self._slots = slots
        self._frames = self._input = self._output = self._native = 0
        self._terminal = None

    def bind_workspace(self, fd):
        self._slots.bind_workspace(fd)

    def _check_terminal(self):
        if self._terminal is not None:
            raise Fault(self._terminal, _MESSAGES[self._terminal])

    def _stop(self, code):
        self._terminal = code
        self._check_terminal()

    @staticmethod
    def _size(size):
        if type(size) is not int or size < 0:
            raise ValueError("Expected a nonnegative wire byte count.")
        return size

    def frame(self, size):
        self._check_terminal()
        size = self._size(size)
        if self._frames == MAX_FRAMES:
            self._stop("MR_BUDGET_FRAMES")
        if size > MAX_INPUT - self._input:
            self._stop("MR_BUDGET_INPUT")
        self._frames += 1
        self._input += size

    def response(self, size):
        self._check_terminal()
        size = self._size(size)
        if size > MAX_OUTPUT - self._output:
            self._stop("MR_BUDGET_OUTPUT")
        self._output += size

    @contextmanager
    def native(self):
        self._check_terminal()
        if self._native == MAX_NATIVE_ATTEMPTS:
            code = "MR_BUDGET_NATIVE_CALLS"
            raise Fault(code, _MESSAGES[code])
        self._native += 1
        with self._slots.acquire():
            yield
