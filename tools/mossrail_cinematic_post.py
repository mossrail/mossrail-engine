"""Native-size cinematic compositing and local subtitle evidence."""
import hashlib
import io
import math
import os
from pathlib import Path
import stat
import unicodedata
import warnings

from mossrail_document import Fault

CODE = "MR_CINEMATIC_POST"
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_PIXELS = 4 * 1024 * 1024
MAX_CUES_PER_SHOT = 32
MAX_TOTAL_CUES = 384
MAX_TIMELINE_MS = 128 * 120_000


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def finite(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def clean(value, limit, *, multiline=False):
    return (type(value) is str and 1 <= len(value) <= limit and "<" not in value and ">" not in value
            and all((multiline and c == "\n") or not unicodedata.category(c).startswith("C") for c in value)
            and len(value.split("\n")) <= (3 if multiline else 1)
            and all(line.strip() for line in value.split("\n")))


def _caption_text(caption):
    if type(caption) is str:
        message, speaker = caption, None
    else:
        need(type(caption) is dict and "text" in caption, "Invalid cinematic subtitle.")
        message, speaker = caption["text"], caption.get("speaker")
    need(clean(message, 240, multiline=True) and (speaker is None or clean(speaker, 64)),
         "Use bounded plain subtitle text with no markup or control characters.")
    return f"{speaker}: {message}" if speaker is not None else message


def _read_png(path):
    try:
        flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW
        with os.fdopen(os.open(path, flags), "rb") as source:
            before = os.fstat(source.fileno())
            need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= MAX_IMAGE_BYTES, "Expected a bounded regular native PNG.")
            data = source.read(MAX_IMAGE_BYTES + 1)
            after = os.fstat(source.fileno())
            need(len(data) == before.st_size == after.st_size and before.st_mtime_ns == after.st_mtime_ns
                 and before.st_ctime_ns == after.st_ctime_ns, "Native PNG changed during review.")
            return data
    except (OSError, TypeError, ValueError):
        raise Fault(CODE, "Cannot read the selected native PNG.") from None


def _write(path, raw):
    try:
        with Path(path).open("xb") as output:
            output.write(raw)
    except (OSError, TypeError, ValueError):
        raise Fault(CODE, "Choose a new local cinematic output file.") from None


def _font(ImageFont, size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Built-in bitmap default on older Pillow.
        return ImageFont.load_default()


def _subtitle(image, text, bar, Image, ImageDraw, ImageFont):
    width, height = image.size
    need(width >= 64 and height >= 32, "Frame is too small for a readable subtitle.")
    size = max(12, min(26, height // 16))
    font = _font(ImageFont, size)
    edge = max(3, width // 28)
    pad = max(3, size // 4)
    xlimit = width - 2 * (edge + pad)
    lines = []
    # Split only as much as needed to fit native pixels. Long individual
    # words also wrap; no implicit clipping or subtitle omission.
    for paragraph in text.split("\n"):
        while paragraph:
            if font.getlength(paragraph) <= xlimit:
                lines.append(paragraph)
                break
            take = 0
            for i in range(1, len(paragraph)+1):
                if font.getlength(paragraph[:i]) > xlimit:
                    break
                take = i
            need(take > 0, "Subtitle glyph does not fit the native frame.")
            split = paragraph.rfind(" ", 0, take+1)
            if split > 0:
                take = split
            lines.append(paragraph[:take].rstrip())
            paragraph = paragraph[take:].lstrip()
    need(1 <= len(lines) <= 6, "Subtitle cannot fit the native frame within six lines.")
    content = "\n".join(lines)
    with Image.new("RGBA", image.size) as overlay:
        draw = ImageDraw.Draw(overlay)
        spacing = max(2, size // 5)
        left, top, right, bottom = draw.multiline_textbbox((0, 0), content, font=font, spacing=spacing, align="center")
        text_w, text_h = math.ceil(right-left), math.ceil(bottom-top)
        shape_w, shape_h = text_w + pad*2, text_h + pad*2
        box_x = (width - shape_w) // 2
        # Prefer the bottom bar when it can contain the box; otherwise keep
        # the subtitle just above the bar or the bottom screen margin.
        margin = max(2, height // 40)
        box_y = (height - bar + (bar-shape_h)//2 if bar >= shape_h + 2*margin
                 else height - bar - margin - shape_h)
        need(box_x >= 0 and box_y >= 0, "Subtitle cannot fit the native frame.")
        draw.rectangle((box_x, box_y, box_x+shape_w-1, box_y+shape_h-1), fill=(0, 0, 0, 215))
        draw.multiline_text((box_x+pad-left, box_y+pad-top), content, font=font,
                            fill=(255,255,255,255), spacing=spacing, align="center")
        image.alpha_composite(overlay)


def finish_frame(png_path, out_path, post, caption=None, fade=0.0):
    """Composite at native pixel dimensions; screen-space blur is not lens DOF."""
    need(type(post) is dict and post.keys() == {"exposure_pct","letterbox_px","focus_rect","blur_radius"}
         and integer(post["exposure_pct"], 0, 200) and integer(post["letterbox_px"], 0, 60)
         and integer(post["blur_radius"], 0, 8) and finite(fade, 0, 1),
         "Invalid cinematic postprocess exposure, bars, blur or fade.")
    exposure, bar, focus, radius = (post[key] for key in ("exposure_pct","letterbox_px","focus_rect","blur_radius"))
    need(focus is None or type(focus) is list and len(focus) == 4
         and all(type(i) is int for i in focus), "Focus must be a rectangle in native pixels.")
    cue = _caption_text(caption) if caption is not None else None
    raw = _read_png(png_path)
    try:
        from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    except ImportError:
        raise Fault(CODE, "Pillow is required for cinematic postprocessing.") from None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as source:
                width, height = source.size
                need(1 <= width * height <= MAX_PIXELS and not source.is_animated,
                     "Expected a nonanimated native PNG within the pixel budget.")
                source.verify()
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as source:
                image = source.convert("RGBA")
        with image:
            need(bar*2 < height, "Letterbox bars leave no native image area.")
            if focus is not None:
                x,y,w,h = focus
                need(0 <= x < width and 0 <= y < height and 1 <= w <= width-x and 1 <= h <= height-y,
                     "Focus rectangle must be entirely inside the native frame.")
                bounds = (x, y, x+w, y+h)
            if exposure != 100:
                with ImageEnhance.Brightness(image).enhance(exposure/100) as adjusted:
                    image.paste(adjusted)
            if radius:
                # In straight RGBA the exact selected region is restored;
                # no frame resize or blending occurs inside that rectangle.
                with image.filter(ImageFilter.GaussianBlur(radius)) as blurred:
                    if focus is not None:
                        with image.crop(bounds) as sharp:
                            blurred.paste(sharp, (x,y))
                    image.paste(blurred)
            if bar:
                image.paste((0,0,0,255), (0,0,width,bar))
                image.paste((0,0,0,255), (0,height-bar,width,height))
            if fade:
                with Image.new("RGBA", image.size, (0,0,0,round(255*fade))) as black:
                    image.alpha_composite(black)
            if cue is not None:
                _subtitle(image, cue, bar, Image, ImageDraw, ImageFont)
            encoded = io.BytesIO()
            image.save(encoded, format="PNG")
            cooked = encoded.getvalue()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise Fault(CODE, "Cannot process the selected native PNG or subtitle.") from None
    need(len(cooked) <= MAX_IMAGE_BYTES, "Postprocessed PNG exceeds its byte budget.")
    _write(out_path, cooked)
    return {"width": width, "height": height, "sha256": hashlib.sha256(cooked).hexdigest(),
            "bytes": len(cooked), "caption_applied": cue is not None}


def _cue(source, duration):
    need(type(source) is dict and {"from_ms","to_ms","text"} <= source.keys()
         <= {"from_ms","to_ms","text","speaker"} and integer(source["from_ms"], 0, duration-1)
         and integer(source["to_ms"], source["from_ms"]+1, duration)
         and ("speaker" not in source or clean(source["speaker"], 64)), "Invalid local subtitle cue or timing.")
    _caption_text(source)
    return dict(source)


def _stamp(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def captions(shots, timeline, out):
    """Write local SRT with absolute intervals on the selected branch only."""
    need(type(shots) is dict and 1 <= len(shots) <= 128 and type(timeline) is dict
         and type(timeline.get("shots")) is list and 1 <= len(timeline["shots"]) <= len(shots)
         and integer(timeline.get("duration_ms"), 1, MAX_TIMELINE_MS),
         "Invalid cinematic subtitle shot timeline.")
    local = {}
    total = 0
    for name, shot in shots.items():
        need(type(name) is str and type(shot) is dict and integer(shot.get("duration_ms"), 1, 120_000)
             and type(shot.get("subtitles")) is list and len(shot["subtitles"]) <= MAX_CUES_PER_SHOT,
             "Expected bounded subtitle cues for each shot.")
        total += len(shot["subtitles"])
        need(total <= MAX_TOTAL_CUES, "Subtitle cue count exceeds its budget.")
        cues = sorted((_cue(cue, shot["duration_ms"]) for cue in shot["subtitles"]), key=lambda cue: cue["from_ms"])
        need(all(a["to_ms"] <= b["from_ms"] for a,b in zip(cues,cues[1:])), "Subtitle cues within a shot must not overlap.")
        local[name] = cues

    projected, seen = [], set()
    end = 0
    for row in timeline["shots"]:
        need(type(row) is dict and type(row.get("id")) is str and row["id"] in shots and row["id"] not in seen
             and type(row.get("start_ms")) is int and row["start_ms"] == end,
             "Subtitle shot timeline must be sequential and nonrepeating.")
        name, start = row["id"], row["start_ms"]
        seen.add(name)
        end = start + shots[name]["duration_ms"]
        projected.extend({**cue, "shot":name, "from_ms":start+cue["from_ms"], "to_ms":start+cue["to_ms"]}
                         for cue in local[name])
    need(end == timeline["duration_ms"], "Subtitle timeline duration disagrees with the selected shots.")
    srt = "".join(f"{i}\n{_stamp(cue['from_ms'])} --> {_stamp(cue['to_ms'])}\n{_caption_text(cue)}\n\n"
                  for i,cue in enumerate(projected,1))
    _write(Path(out)/"subtitles.srt", srt.encode("utf-8"))
    return projected
