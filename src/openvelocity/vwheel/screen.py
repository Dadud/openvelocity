"""Draws what the wheel's screen would show, from the owner's private page and picture files. Simulation only.

    python -m openvelocity.vwheel.screen generated/openfw ASSETS --out generated/screen [--show FILE --start FILE]

The screen's own program is in no file we have. So this follows what its maker, DWIN, documents for the drawing commands, and
is no proof of what the real one shows. ASSETS holds what `openvelocity.tuner_assets` takes out of the Tuner. Guessed here:

- The letters. The screen's own font is in no file either; another font of the same cell size stands in.
- Which pixels of a picture count as see-through: those close to its corner's color.
- The pictures come with the Tuner, the newest pages from the maker's server. A few pages name pictures the Tuner doesn't have.

What can't be drawn is listed in `View.missing`, never left out silently. Keep the output out of git: the pictures are the maker's.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping

from ..dgus_catalog import parse_initialization, parse_show
from ..dgus_icl import catalog, normalize_jpeg

if TYPE_CHECKING:
    from PIL import Image

SIZE = (854, 480)
BACKGROUNDS = 16                       # the library that holds the page backgrounds, by page number
NEAR = 48                              # how far a see-through pixel may be from the corner's color, a guess


class Library:
    """One picture library, unpacked as it is needed."""

    def __init__(self, data: bytes):
        self.data, self.entries = data, {e["id"]: e for e in catalog(data)["entries"]}
        self.drawn: dict[int, Image.Image] = {}

    def picture(self, number: int) -> Image.Image | None:
        from PIL import Image
        if number not in self.entries:
            return None
        if number not in self.drawn:
            e = self.entries[number]
            self.drawn[number] = Image.open(BytesIO(normalize_jpeg(self.data[e["jpeg_offset"]:e["end_offset"]]))).convert("RGB")
        return self.drawn[number]


@dataclass
class View:
    image: Any
    shown: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def icon_for(value: int, bounds: list[int], icons: list[int]) -> int | None:
    """The picture a value picks; outside its bounds nothing is shown."""
    return icons[0] + value - bounds[0] if bounds[0] <= value <= bounds[1] else None


def number_text(value: int, kind: int, whole: int, decimals: int) -> str:
    """A number as the screen writes it: signed, without leading zeros, with a fixed place for the point."""
    bits = {0: 16, 1: 32, 2: 8, 3: 8}.get(kind)
    if bits is None:
        raise ValueError(f"number kind {kind} is not modelled")
    if kind < 2 and value >> bits - 1:
        value -= 1 << bits
    digits = str(abs(value)).rjust(decimals + 1, "0")[-(whole + decimals):]
    text = f"{digits[:-decimals]}.{digits[-decimals:]}" if decimals else digits
    return "-" + text if value < 0 else text


class Pages:
    def __init__(self, show: bytes, start: bytes, libraries: Mapping[int, bytes]):
        self.data, self.pages = show, parse_show(show, include_details=True)["pages"]
        self.start = {w["vp"]: w["value"] for w in parse_initialization(start)["nonzero_words"]}
        self.libraries = {number: Library(data) for number, data in libraries.items()}

    def draw(self, page: int, values: Mapping[int, int]) -> View:
        """`values` are what the main chip wrote. Anything else has its value from the start file, or 0."""
        from PIL import Image
        view = View(Image.new("RGB", SIZE))
        if not 0 <= page < len(self.pages):
            view.missing.append(f"page {page}")
            return view
        background = self.libraries[BACKGROUNDS].picture(page) if BACKGROUNDS in self.libraries else None
        if background:
            view.image.paste(background, (0, 0))
        else:
            view.missing.append(f"background {page}")

        def word(at: int) -> int:
            return values.get(at, self.start.get(at, 0))
        for c in self.pages[page]["controls"]:
            {0x00: self._icon, 0x10: self._number, 0x11: self._text}.get(c["type"], self._other)(view, c, word)
        return view

    def _other(self, view: View, c: dict, word: Any) -> None:
        view.missing.append(f"control {c['type']:#x} at {c['vp']:#x}")

    def _icon(self, view: View, c: dict, word: Any) -> None:
        from PIL import Image, ImageChops
        d = c["details"]
        number = icon_for(word(c["vp"]), d["value_bounds_raw"], d["icon_bounds"])
        if number is None:
            return
        name = f"{d['icon_library']}:{number}"
        library = self.libraries.get(d["icon_library"])
        picture = library.picture(number) if library else None
        if picture is None:
            view.missing.append(f"picture {name}")
            return
        mask = None
        if not self.data[c["offset"] + 0x15]:           # see-through
            corner = Image.new("RGB", picture.size, picture.getpixel((0, 0)))
            away = ImageChops.difference(picture, corner).split()
            mask = ImageChops.lighter(ImageChops.lighter(away[0], away[1]), away[2]).point(lambda v: 255 if v > NEAR else v * 255 // NEAR)
        view.image.paste(picture, tuple(d["origin"]), mask)
        view.shown.append(f"picture {name}")

    def _write(self, view: View, text: str, at: tuple[int, int], cell: tuple[int, int], color: int) -> None:
        from PIL import ImageDraw, ImageFont
        rgb = ((color >> 11) * 255 // 31, (color >> 5 & 63) * 255 // 63, (color & 31) * 255 // 31)
        draw, font = ImageDraw.Draw(view.image), ImageFont.load_default(cell[1] * 0.75)
        for i, letter in enumerate(text):
            draw.text((at[0] + cell[0] * (i + 0.5), at[1] + cell[1] / 2), letter, rgb, font, anchor="mm")
        view.shown.append(f"text {text!r}")

    def _number(self, view: View, c: dict, word: Any) -> None:
        d, raw = c["details"], self.data[c["offset"]:c["offset"] + 32]
        align, whole, decimals, kind, units = raw[0x10:0x15]
        value = word(c["vp"])
        value = {1: value << 16 | word(c["vp"] + 1), 2: value >> 8, 3: value & 255}.get(kind, value)
        text = number_text(value, kind, whole, decimals) + raw[0x15:0x15 + units].decode("latin-1")
        wide = d["font_x_dots"]
        x, y = d["origin"]
        room = wide * (whole + decimals + bool(decimals) + units)
        x += {0: 0, 1: room - wide * len(text), 2: (room - wide * len(text)) // 2}[align]
        self._write(view, text, (x, y), (wide, 2 * wide), d["color_rgb565"])

    def _text(self, view: View, c: dict, word: Any) -> None:
        d = c["details"]
        raw = b"".join(word(c["vp"] + i).to_bytes(2, "big") for i in range((d["text_length_bytes"] + 1) // 2))
        text = raw[:d["text_length_bytes"]].split(b"\xff")[0].split(b"\0")[0].decode("latin-1")
        if text:
            self._write(view, text, tuple(d["box"][:2]), tuple(d["font_dots"]), d["color_rgb565"])


def load(assets: Path, show: Path | None = None, start: Path | None = None) -> Pages:
    return Pages((show or assets / "14showfile.bin").read_bytes(), (start or assets / "22_config.bin").read_bytes(),
                 {16: (assets / "16_bg.icl").read_bytes(), 23: (assets / "23_icon.icl").read_bytes()})


def main(argv: list[str] | None = None) -> int:
    from .scenarios import Lab
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="holds panel.bin and main.bin")
    parser.add_argument("assets", type=Path)
    parser.add_argument("--show", type=Path)
    parser.add_argument("--start", type=Path)
    parser.add_argument("--out", type=Path, default=Path("generated/screen"))
    args = parser.parse_args(argv)
    pages = load(args.assets, args.show, args.start)
    w = Lab((args.folder / "panel.bin").read_bytes(), (args.folder / "main.bin").read_bytes()).wheel()
    if not w.ready():
        parser.exit(1, "the wheel did not start\n")
    args.out.mkdir(parents=True, exist_ok=True)
    w.run(500)
    view = pages.draw(w.screen.page, w.screen.values)
    view.image.save(args.out / f"page-{w.screen.page}.png")
    print(f"page {w.screen.page}: {', '.join(view.shown)}")
    for what in view.missing:
        print(f"  not drawn: {what}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
