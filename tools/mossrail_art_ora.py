"""Deterministic flat OpenRaster exchange for already-authored pixel layers."""
from io import BytesIO
import re
import stat
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image, UnidentifiedImageError
from mossrail_document import Fault, fail

MIMETYPE = b"image/openraster"
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_PNG = 8 * 1024 * 1024
MAX_XML = 64 * 1024
MAX_LAYERS = 32
MAX_AXIS = 4096
MAX_PIXELS = 4 * 1024 * 1024
MAX_LAYER_PIXELS = 16 * 1024 * 1024
LAYER_PATH = re.compile(r"data/[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}\.png\Z")
INT = re.compile(r"-?[0-9]{1,7}\Z")
OPAQUE = re.compile(r"1(?:\.0{1,16})?\Z")
REQUIRED = {"mimetype", "stack.xml"}
EXTRAS = {"mergedimage.png", "Thumbnails/thumbnail.png"}


def need(ok, code, message):
    if not ok:
        fail("MR_ART_ORA_" + code, message)


def dimensions(width, height):
    need(type(width) is int and type(height) is int and 1 <= width <= MAX_AXIS and 1 <= height <= MAX_AXIS
         and width * height <= MAX_PIXELS, "LIMIT", "OpenRaster canvas exceeds the native pixel budget.")


def author_name(name):
    return type(name) is str and 1 <= len(name) <= 128 and bool(name.strip()) and all(
        c.isprintable() and not 0xd800 <= ord(c) <= 0xdfff and ord(c) not in (0xfffe, 0xffff)
        for c in name)


def coordinates(x, y):
    need(type(x) is int and type(y) is int and abs(x) <= MAX_AXIS * 4 and abs(y) <= MAX_AXIS * 4,
         "SCHEMA", "OpenRaster layer positions must be bounded integers.")


def png(raw):
    need(type(raw) is bytes and 0 < len(raw) <= MAX_PNG, "LIMIT", "OpenRaster PNG exceeds its byte cap.")
    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            dimensions(*image.size)
            need(getattr(image, "n_frames", 1) == 1, "PNG", "OpenRaster layers must be static PNG images.")
            # Validate all original chunks before decoding to the temporary composition.
            image.verify()
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            return image.convert("RGBA")
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise Fault("MR_ART_ORA_PNG", "Invalid OpenRaster layer PNG.") from exc


def zip_entry(archive, path, raw, *, store=False):
    member = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
    member.create_system = 3
    member.external_attr = (stat.S_IFREG | 0o644) << 16
    archive.writestr(member, raw, compress_type=zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED,
                     compresslevel=None if store else 6)


def compose(width, height, raster):
    merged = Image.new("RGBA", (width, height))
    for image, x, y in reversed(raster):
        l, t = max(0, x), max(0, y)
        r, b = min(width, x + image.width), min(height, y + image.height)
        if l < r and t < b:
            merged.alpha_composite(image.crop((l-x, t-y, r-x, b-y)), dest=(l, t))
    output = BytesIO()
    merged.save(output, format="PNG")
    return output.getvalue()


def pack(width, height, layers):
    """Pack layers in OpenRaster top-to-bottom order with unmodified PNG bytes."""
    dimensions(width, height)
    need(type(layers) is list and 1 <= len(layers) <= MAX_LAYERS,
         "LIMIT", "Expected one to 32 supplied OpenRaster layers.")
    root = ET.Element("image", {"version": "0.0.3", "w": str(width), "h": str(height)})
    stack = ET.SubElement(root, "stack")
    buffer = BytesIO()
    raster, total, pixels = [], 0, 0
    with zipfile.ZipFile(buffer, "w") as archive:
        zip_entry(archive, "mimetype", MIMETYPE, store=True)
        for i, layer in enumerate(layers):
            need(type(layer) is dict and layer.keys() == {"name", "x", "y", "png"}
                 and author_name(layer["name"]), "SCHEMA", "Invalid OpenRaster layer or name.")
            coordinates(layer["x"], layer["y"])
            image = png(layer["png"])
            pixels += image.width * image.height
            total += len(layer["png"])
            need(pixels <= MAX_LAYER_PIXELS and total <= MAX_TOTAL, "LIMIT",
                 "Cumulative layer pixel or byte budget exceeded.")
            src = f"data/layer{i:03d}.png"
            ET.SubElement(stack, "layer", {"name": layer["name"], "src": src,
                "x": str(layer["x"]), "y": str(layer["y"]), "visibility": "visible",
                "opacity": "1.0", "composite-op": "svg:src-over"})
            zip_entry(archive, src, layer["png"])
            raster.append((image, layer["x"], layer["y"]))
        xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        merged = compose(width, height, raster)
        need(len(merged) <= MAX_PNG and total + len(merged) + len(xml) + len(MIMETYPE) <= MAX_TOTAL,
             "LIMIT", "Merged image or package exceeds its byte budget.")
        zip_entry(archive, "stack.xml", xml)
        zip_entry(archive, "mergedimage.png", merged)
    output = buffer.getvalue()
    need(len(output) <= MAX_ARCHIVE, "LIMIT", "OpenRaster archive exceeds its byte cap.")
    return output


def signed_int(value):
    need(type(value) is str and INT.fullmatch(value), "SCHEMA", "Invalid OpenRaster integer attribute.")
    return int(value)


def members(archive):
    entries = archive.infolist()
    need(bool(entries) and 3 <= len(entries) <= MAX_LAYERS + 4
         and entries[0].header_offset == 0 and entries[0].filename == "mimetype" and entries[0].compress_type == zipfile.ZIP_STORED,
         "ZIP", "OpenRaster needs first stored mimetype and a bounded member list.")
    table, folded, total = {}, set(), 0
    for entry in entries:
        path = entry.filename
        mode = stat.S_IFMT(entry.external_attr >> 16)
        limit = len(MIMETYPE) if path == "mimetype" else MAX_XML if path == "stack.xml" else MAX_PNG
        need(path == entry.orig_filename and path.casefold() not in folded
             and (path in REQUIRED or path in EXTRAS or LAYER_PATH.fullmatch(path))
             and mode in (0, stat.S_IFREG) and not entry.is_dir()
             and entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
             and entry.flag_bits & 1 == 0 and 0 < entry.file_size <= limit,
             "ZIP", "Unexpected or unsafe OpenRaster archive member.")
        total += entry.file_size
        need(total <= MAX_TOTAL, "LIMIT", "OpenRaster cumulative member bytes exceed the limit.")
        folded.add(path.casefold())
        table[path] = entry
    need(REQUIRED <= table.keys(), "ZIP", "OpenRaster archive is missing required members.")
    return table


def unpack(raw):
    """Read a bounded flat, visible, opaque source-over OpenRaster stack."""
    need(type(raw) is bytes and 0 < len(raw) <= MAX_ARCHIVE,
         "LIMIT", "Expected a bounded serialized OpenRaster archive.")
    try:
        with zipfile.ZipFile(BytesIO(raw), "r") as archive:
            table = members(archive)
            need(archive.read(table["mimetype"]) == MIMETYPE, "ZIP", "Incorrect OpenRaster mimetype.")
            xml = archive.read(table["stack.xml"])
            try:
                decoded = xml.decode("utf-8")
            except UnicodeError as exc:
                raise Fault("MR_ART_ORA_XML", "Expected UTF-8 OpenRaster stack XML.") from exc
            # Decode before checking, so UTF-16 cannot disguise a declaration.
            need("<!DOCTYPE" not in decoded.upper() and "<!ENTITY" not in decoded.upper(),
                 "XML", "External declarations are not accepted in OpenRaster.")
            root = ET.fromstring(decoded)
            need(root.tag == "image" and root.attrib.keys() <= {"version", "w", "h", "name", "xres", "yres"}
                 and len(root) == 1 and root[0].tag == "stack" and not root[0].attrib,
                 "SCHEMA", "Expected a flat OpenRaster image stack.")
            w, h = signed_int(root.get("w")), signed_int(root.get("h"))
            dimensions(w, h)
            stack = root[0]
            need(1 <= len(stack) <= MAX_LAYERS, "LIMIT", "OpenRaster layer count exceeds its budget.")
            layers, matched, pixels = [], set(), 0
            for object_ in stack:
                need(object_.tag == "layer" and len(object_) == 0
                     and object_.attrib.keys() <= {"name", "src", "x", "y", "visibility", "opacity",
                                                  "composite-op", "selected"}
                     and author_name(object_.get("name"))
                     and object_.get("visibility", "visible") == "visible"
                     and OPAQUE.fullmatch(object_.get("opacity", "1"))
                     and object_.get("composite-op", "svg:src-over") == "svg:src-over"
                     and object_.get("selected", "false") in ("true", "false"),
                     "SCHEMA", "Only visible full-opacity source-over flat layers are supported.")
                path = object_.get("src", "")
                need(LAYER_PATH.fullmatch(path) and path in table and path not in matched, "ZIP",
                     "Missing or repeated OpenRaster layer source.")
                x, y = signed_int(object_.get("x", "0")), signed_int(object_.get("y", "0"))
                coordinates(x, y)
                artwork = archive.read(table[path])
                image = png(artwork)
                pixels += image.width * image.height
                need(pixels <= MAX_LAYER_PIXELS, "LIMIT", "OpenRaster layer pixel budget exceeded.")
                layers.append({"name": object_.get("name"), "x": x, "y": y, "png": artwork})
                matched.add(path)
            need(matched == (table.keys() - REQUIRED - EXTRAS), "ZIP", "Unreferenced OpenRaster layer source.")
            for path in EXTRAS & table.keys():
                preview = png(archive.read(table[path]))
                if path == "mergedimage.png":
                    need(preview.size == (w, h), "PNG", "Merged preview dimensions do not match the canvas.")
            return {"width": w, "height": h, "layers": layers}
    except (zipfile.BadZipFile, ET.ParseError, RuntimeError, OSError, ValueError, KeyError) as exc:
        raise Fault("MR_ART_ORA_INPUT", "Could not read the bounded OpenRaster interchange file.") from exc
