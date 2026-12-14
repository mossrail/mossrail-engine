"""Pinned offline virtual texture pages for CPU composition.

A manifest lists individual existing PNG pages by mip index and tile coordinates.
Call TextureStream.from_manifest(ws, "textures/terrain.json", 1024 * 1024)
and stream.sample(0, x, y, fallback=True) while composing a surface. The
budget is resident RGBA bytes; a single candidate is staged before eviction,
and external page handles may outlive eviction. No GPU residency is implied.
"""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from threading import RLock

from mossrail_document import Fault, Workspace, address, decode

SCHEMA = "mossrail.texture-pages/v1"
MAX_MANIFEST = 2 * 1024**2
MAX_PAGES = 8192
MAX_DIM = 65536
MAX_EDGE = 512
MAX_BUDGET = 64 * 1024**2
MAX_PNG = 2 * 1024**2
_PIN = re.compile(r"[a-f0-9]{64}")


def _require(ok, code="SCHEMA"):
    if not ok:
        raise Fault("MR_RENDER3D_TEXTURE_" + code, "Virtual texture page or stream request rejected.")


def _int(v, lo, hi):
    return type(v) is int and lo <= v <= hi


@dataclass(frozen=True, slots=True)
class Page:
    mip: int
    x: int
    y: int
    width: int
    height: int
    rgba: bytes
    source_sha256: str

    def texel(self, x, y):
        _require(_int(x, 0, self.width - 1) and _int(y, 0, self.height - 1), "COORDINATE")
        i = 4 * (y * self.width + x)
        return tuple(self.rgba[i:i+4])


class TextureStream:
    def __init__(self, root, manifest, budget_bytes):
        _require(type(manifest) is dict and manifest.keys() ==
                 {"schema", "width", "height", "page_size", "levels", "pages"} and
                 manifest["schema"] == SCHEMA)
        _require(_int(budget_bytes, 4, MAX_BUDGET), "BUDGET")
        width, height, edge, levels = (manifest[k] for k in ("width", "height", "page_size", "levels"))
        _require(_int(width, 1, MAX_DIM) and _int(height, 1, MAX_DIM) and _int(edge, 1, MAX_EDGE))
        _require(_int(levels, 1, (max(width, height) - 1).bit_length() + 1))
        pages = manifest["pages"]
        _require(type(pages) is list and 1 <= len(pages) <= MAX_PAGES)
        self._width, self._height, self._edge, self._levels = width, height, edge, levels
        self._root = root if isinstance(root, Workspace) else Path(root).resolve(strict=True)
        declarations = {}
        for page in pages:
            _require(type(page) is dict and page.keys() == {"mip", "x", "y", "path", "sha256"})
            m, x, y, path, pin = (page[f] for f in ("mip", "x", "y", "path", "sha256"))
            _require(_int(m, 0, levels - 1) and type(path) is str and path.lower().endswith(".png") and
                     type(pin) is str and _PIN.fullmatch(pin))
            address(path)
            self._page_size(m, x, y)
            key = (m, x, y)
            _require(key not in declarations)
            declarations[key] = (path, pin)
        self._declared = declarations
        self._budget = budget_bytes
        self._pages = OrderedDict()
        self._bytes = self._hits = self._misses = self._reads = self._evictions = self._fallbacks = 0
        self._lock = RLock()

    @classmethod
    def from_manifest(cls, root, path, budget_bytes):
        _require(type(path) is str and path.lower().endswith(".json"))
        if not isinstance(root, Workspace):
            with Workspace(root, Path(root)/"build/engine", read_only=True) as ws:
                raw, _ = ws.read(path, MAX_MANIFEST)
            return cls(root, decode(raw), budget_bytes)
        raw, _ = root.read(path, MAX_MANIFEST)
        return cls(root, decode(raw), budget_bytes)

    def dimensions(self, mip):
        _require(_int(mip, 0, self._levels - 1), "COORDINATE")
        divisor = 1 << mip
        return ((self._width + divisor - 1) // divisor, (self._height + divisor - 1) // divisor)

    def _page_size(self, mip, x, y):
        w, h = self.dimensions(mip)
        p = self._edge
        _require(_int(x, 0, (w - 1) // p) and _int(y, 0, (h - 1) // p), "COORDINATE")
        return min(p, w - x*p), min(p, h - y*p)

    def _read(self, path):
        try:
            if isinstance(self._root, Workspace):
                return self._root.read(path, MAX_PNG)[0]
            with Workspace(self._root, self._root/"build/engine", read_only=True) as root:
                return root.read(path, MAX_PNG)[0]
        except (OSError, Fault):
            raise Fault("MR_RENDER3D_TEXTURE_READ", "Could not read bounded workspace texture page.") from None

    @staticmethod
    def _rgba(raw, width, height):
        try:
            from PIL import Image
        except ImportError:
            raise Fault("MR_RENDER3D_TEXTURE_DEPENDENCY", "Pillow required to decode texture pages.") from None
        _require(len(raw)>=29 and raw.startswith(b"\x89PNG\r\n\x1a\n") and raw[12:16]==b"IHDR" and
                 raw[24] in (1,2,4,8), "FORMAT")
        try:
            with Image.open(BytesIO(raw), formats=["PNG"]) as image:
                _require(image.size == (width,height), "DIMENSIONS")
                _require(not getattr(image,"is_animated",False), "FORMAT")
                return image.convert("RGBA").tobytes()
        except Image.DecompressionBombError:
            raise Fault("MR_RENDER3D_TEXTURE_FORMAT", "Texture page exceeds decoder limits.") from None
        except (OSError, SyntaxError, EOFError, ValueError):
            raise Fault("MR_RENDER3D_TEXTURE_FORMAT", "Texture page is not a decodable static PNG.") from None

    def load(self, mip, page_x, page_y):
        width, height = self._page_size(mip, page_x, page_y)
        key = (mip, page_x, page_y)
        with self._lock:
            if key in self._pages:
                self._hits += 1
                self._pages.move_to_end(key)
                return self._pages[key]
            self._misses += 1
            entry = self._declared.get(key)
            _require(entry is not None, "MISSING")
            n = width * height * 4
            _require(n <= self._budget, "BUDGET")
            path, pin = entry
            raw = self._read(path)
            _require(sha256(raw).hexdigest() == pin, "PIN")
            rgba = self._rgba(raw, width, height)
            _require(len(rgba) == n, "FORMAT")
            page = Page(mip, page_x, page_y, width, height, rgba, pin)
            while self._bytes + n > self._budget:
                _, old = self._pages.popitem(last=False)
                self._bytes -= len(old.rgba)
                self._evictions += 1
            self._pages[key] = page
            self._bytes += n
            self._reads += 1
            return page

    def sample(self, mip, x, y, *, fallback=False):
        """Sample exact nearest texel; optionally ascend only across undeclared pages."""
        w, h = self.dimensions(mip)
        _require(_int(x, 0, w-1) and _int(y, 0, h-1) and type(fallback) is bool, "COORDINATE")
        edge = self._edge
        with self._lock:
            for actual in range(mip, self._levels if fallback else mip + 1):
                gx, gy = x >> (actual-mip), y >> (actual-mip)
                px, lx = divmod(gx, edge)
                py, ly = divmod(gy, edge)
                if fallback and (actual,px,py) not in self._declared:
                    continue
                page = self.load(actual,px,py)
                if actual != mip:
                    self._fallbacks += 1
                return page.texel(lx,ly)
            raise Fault("MR_RENDER3D_TEXTURE_MISSING", "No declared source page at requested texture coordinate.")

    def stats(self):
        """LRU keys are ordered oldest to most recent; bytes count resident storage."""
        with self._lock:
            return {"budget_bytes":self._budget,"resident_bytes":self._bytes,
                    "resident_lru":[list(key) for key in self._pages],
                    "declared_pages":len(self._declared),"hits":self._hits,"misses":self._misses,
                    "verified_loads":self._reads,"evictions":self._evictions,"fallbacks":self._fallbacks,
                    "scope":"cpu-decoded-rgba-residency-only"}
