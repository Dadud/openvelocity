"""Render a dash skin package to an image, offline. Needs Pillow (the `dashboard` extra).

A package is a folder with a show file (`14*.bin`), an initialization file (`22*.bin`) and
icon libraries (`<number>*.icl`). The result is an approximation: the panel's own fonts,
animation and live values aren't available, so text uses a stand-in font and each control
is drawn at its initial value. Nothing is sent to a device.
"""

from __future__ import annotations

import io
import math
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import dgus_catalog, dgus_icl

SIZE = (854, 480)  # panel resolution, from the full-screen backgrounds


class PreviewError(ValueError):
    """The package can't be previewed. The message is safe to show."""


def _pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ModuleNotFoundError as exc:
        raise PreviewError("preview needs Pillow: python -m pip install -e '.[dashboard]'") from exc
    return Image, ImageDraw, ImageFont


@dataclass
class Package:
    show: dict
    init: bytes
    libraries: dict[int, bytes]
    slots: dict[int, dict[int, dict]] = field(default_factory=dict)

    @property
    def pages(self) -> list[dict]:
        return self.show["pages"]

    def word(self, vp: int) -> int | None:
        """Initial value of a variable, or None outside the initialization file."""
        if 0x1000 <= vp and vp * 2 + 2 <= min(len(self.init), 0x20000):
            return struct.unpack_from(">H", self.init, vp * 2)[0]
        return None

    def icon(self, library: int, number: int):
        """The decoded image for one icon slot, or None if the package lacks it."""
        data = self.libraries.get(library)
        if data is None:
            return None
        if library not in self.slots:
            self.slots[library] = {e["id"]: e for e in dgus_icl.catalog(data)["entries"]}
        entry = self.slots[library].get(number)
        if entry is None:
            return None
        Image, _, _ = _pillow()
        jpeg = dgus_icl.normalize_jpeg(data[entry["jpeg_offset"]:entry["end_offset"]])
        image = Image.open(io.BytesIO(jpeg))
        if image.width * image.height > 4 * SIZE[0] * SIZE[1]:
            raise PreviewError(f"icon {number} in library {library} is too large")
        return image.convert("RGB")


def load(folder: str | Path) -> Package:
    folder = Path(folder)
    if not folder.is_dir():
        raise PreviewError(f"not a folder: {folder}")
    shows, inits, libraries = [], [], {}
    for path in sorted(folder.iterdir()):
        m = re.match(r"(\d+)", path.name)
        if not m or not path.is_file():
            continue
        number, suffix = int(m.group(1)), path.suffix.lower()
        if suffix == ".icl":
            if number in libraries:
                raise PreviewError(f"two icon libraries numbered {number} in {folder}")
            libraries[number] = path.read_bytes()
        elif suffix == ".bin" and "md5" not in path.name.lower():
            {14: shows, 22: inits}.get(number, []).append(path)
    if len(shows) != 1 or len(inits) != 1:
        raise PreviewError(f"expected one 14*.bin and one 22*.bin file in {folder}")
    try:
        show = dgus_catalog.parse_show(shows[0].read_bytes(), include_details=True)
        init = inits[0].read_bytes()
        dgus_catalog.parse_initialization(init)
    except (ValueError, struct.error) as exc:
        raise PreviewError(f"cannot read package: {exc}") from exc
    return Package(show, init, libraries)


def _rgb565(value: int) -> tuple[int, int, int]:
    r, g, b = value >> 11, value >> 5 & 0x3F, value & 0x1F
    return r * 255 // 31, g * 255 // 63, b * 255 // 31


def _map(value: int, a0: int, a1: int, b0: int, b1: int) -> float:
    """Map a value between two ranges, clamped. Either range may descend."""
    if a0 == a1:
        return b0
    return b0 + min(1.0, max(0.0, (value - a0) / (a1 - a0))) * (b1 - b0)


def render(package: Package, page: int = 0):
    """Return (image, notes). Notes list what could not be drawn."""
    Image, ImageDraw, ImageFont = _pillow()
    if not 0 <= page < len(package.pages):
        raise PreviewError(f"page {page} does not exist; the package has pages 0 to {len(package.pages) - 1}")
    canvas = Image.new("RGB", SIZE)
    draw = ImageDraw.Draw(canvas)
    notes = []
    for control in package.pages[page]["controls"]:
        kind, d = control["type"], control.get("details")
        value = package.word(control["vp"]) or 0
        where = f"control at {control['offset']:#x}"
        try:
            if d is None:
                notes.append(f"{where}: type {kind:#x} is not supported")
            elif kind == 0x00:
                (v0, v1), (i0, i1) = d["value_bounds_raw"], d["icon_bounds"]
                if not min(v0, v1) <= value <= max(v0, v1):
                    notes.append(f"{where}: hidden at its initial value")
                    continue
                _paste(canvas, package, d["icon_library"], round(_map(value, v0, v1, i0, i1)), d["origin"], where, notes)
            elif kind == 0x02:
                pos = round(_map(value, *d["input_value_endpoints_raw"], *d["travel_endpoints_raw"]))
                xy = (pos, d["secondary_position"]) if d["axis"] == "horizontal" else (d["secondary_position"], pos)
                _paste(canvas, package, d["icon_library"], d["icon_id"], xy, where, notes)
            elif kind == 0x05:
                icon = package.icon(d["icon_library"], d["icon_id"])
                if icon is None:
                    notes.append(f"{where}: icon {d['icon_id']} is not in library {d['icon_library']}")
                    continue
                angle = _map(value, *d["input_value_endpoints_raw"], *d["angle_endpoints_half_degrees"]) / 2
                _paste_rotated(canvas, icon, angle, d["icon_center"], d["page_center"])
            elif kind == 0x10:
                size = max(8, min(d["font_x_dots"] * 2, 200))
                draw.text(tuple(d["origin"]), str(value), fill=_rgb565(d["color_rgb565"]),
                          font=ImageFont.load_default(size))
            elif kind == 0x11:
                raw = package.init[control["vp"] * 2:control["vp"] * 2 + d["text_length_bytes"]]
                text = raw.split(b"\0", 1)[0].split(b"\xff", 1)[0].decode("ascii", "replace")
                size = max(8, min(d["font_dots"][1], 200))
                draw.text(tuple(d["box"][:2]), text, fill=_rgb565(d["color_rgb565"]), font=ImageFont.load_default(size))
            else:
                notes.append(f"{where}: animation is not drawn")
        except (OSError, struct.error, ValueError) as exc:
            notes.append(f"{where}: {exc}")
    return canvas, notes


def _paste(canvas, package, library, number, origin, where, notes) -> None:
    icon = package.icon(library, number)
    if icon is None:
        notes.append(f"{where}: icon {number} is not in library {library}")
    else:
        canvas.paste(icon, tuple(origin))


def _paste_rotated(canvas, icon, degrees: float, center, target) -> None:
    """Rotate clockwise around `center` and put that point at `target`."""
    Image, _, _ = _pillow()
    t = math.radians(degrees)
    cos, sin = math.cos(t), math.sin(t)
    (cx, cy), (tx, ty) = center, target
    # Affine data maps output pixels back to icon pixels.
    data = (cos, sin, cx - cos * tx - sin * ty, -sin, cos, cy + sin * tx - cos * ty)
    mask = Image.new("L", icon.size, 255).transform(canvas.size, Image.Transform.AFFINE, data)
    canvas.paste(icon.transform(canvas.size, Image.Transform.AFFINE, data), (0, 0), mask)
