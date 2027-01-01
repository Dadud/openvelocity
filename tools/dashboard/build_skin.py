#!/usr/bin/env python3
"""Draw OpenVelocity's own look for the wheel's screen and pack it for the display. Offline: no device writes.

    python tools/dashboard/build_skin.py --library OUT                 # our pictures alone, nothing of the maker's
    python tools/dashboard/build_skin.py --archive FOLDER OUT          # and the page file, from the owner's copy

Two files come out. `48_openvelocity.icl` holds our drawings and goes into a picture slot no page of the stock screen
uses. `14ShowFile.bin` is the owner's file with the eight pages our program shows laid out anew. It holds the
maker's work, so it stays out of git. `22_Config.bin` is needed as it is. The same variables as
before feed the new pages, so they work with stock's main program too, and the maker's pictures are never touched.

Whether the real screen takes this is not shown by anything here. Needs Pillow and the free font Inter (OFL).
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable
import io
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from openvelocity import dashboard, dgus_catalog

SIZE = (854, 480)
LIBRARY = 48                       # stock's pages use 16 and 23 only
ALWAYS = 0x1F80                    # a variable nobody writes: stays 0, so what it picks is always shown
BIG = 3                            # draw larger, then shrink: smooth edges
Color = tuple[int, int, int]
NIGHT, PANEL, LINE = (5, 7, 12), (13, 18, 28), (38, 50, 70)
TEXT, DIM = (236, 242, 250), (112, 128, 152)
CYAN, VIOLET, AMBER, RED, GREEN = (0, 222, 255), (126, 92, 255), (255, 176, 32), (255, 48, 84), (36, 232, 140)
FONTS = Path("/usr/share/fonts/opentype/inter")

ITEMS = (  # page, name, what it does, unit, color: in the order of the wheel's menu
    (50, "Strength", "How hard the game can push", "%", CYAN),
    (51, "Center spring", "Pulls the wheel back to the middle", "%", CYAN),
    (53, "Damping", "Takes the nervousness out", "%", CYAN),
    (49, "Smoothing", "Stock\u2019s own setting, 100 is usual", "%", CYAN),
    (16, "Rotation", "From lock to lock", "\u00b0", CYAN),
    (10, "Profile", "Four sets of settings", "", CYAN),
    (26, "Brightness", "Of this screen", "%", CYAN),
)
VALUES = {50: 0x1468, 51: 0x1469, 53: 0x146A, 49: 0x1467, 26: 0x1386}


def font(size: float, weight: str = "Medium") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"InterDisplay-{weight}.otf"), round(size * BIG))


def mix(a: Color, b: Color, part: float) -> Color:
    return tuple(round(x + (y - x) * max(0.0, min(1.0, part))) for x, y in zip(a, b))  # type: ignore[return-value]


class Sheet:
    """A drawing in screen coordinates. `box` is the part of the screen that is kept."""

    def __init__(self, box: tuple[int, int, int, int], under: Image.Image | None = None):
        self.box = box
        self.size = box[2] - box[0], box[3] - box[1]
        self.image = (under.crop(box).resize((self.size[0] * BIG, self.size[1] * BIG), Image.Resampling.BICUBIC) if under
                      else Image.new("RGB", (self.size[0] * BIG, self.size[1] * BIG), NIGHT))

    def at(self, points: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
        return [((x - self.box[0]) * BIG, (y - self.box[1]) * BIG) for x, y in points]

    def draw(self) -> ImageDraw.ImageDraw:
        return ImageDraw.Draw(self.image)

    def shape(self, points: list[tuple[float, float]], color: Color) -> None:
        self.draw().polygon(self.at(points), color)

    def glow(self, paint: Callable[["Sheet"], None], spread: float, strength: float = 1.0) -> None:
        """What `paint` draws on black, blurred, added as light."""
        light = Sheet(self.box)
        light.image.paste((0, 0, 0), (0, 0, *light.image.size))
        paint(light)
        small = light.image.resize((self.size[0], self.size[1]), Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(spread))
        small = small.point(lambda v: round(v * strength))
        self.image = ImageChops.add(self.image, small.resize(self.image.size, Image.Resampling.BICUBIC))

    def text(self, where: tuple[float, float], text: str, size: float, color: Color, weight: str = "Medium",
             anchor: str = "lm", spaced: float = 0.0) -> float:
        """Returns its width on the screen."""
        f = font(size, weight)
        wide = sum(f.getlength(c) + spaced * BIG for c in text) - spaced * BIG if spaced else f.getlength(text)
        x, y = self.at([where])[0]
        x -= {"l": 0.0, "m": wide / 2, "r": wide}[anchor[0]]
        for letter in text if spaced else [text]:
            self.draw().text((x, y), letter, color, f, anchor="l" + anchor[1])
            x += f.getlength(letter) + spaced * BIG
        return wide / BIG

    def done(self) -> Image.Image:
        return self.image.resize(self.size, Image.Resampling.LANCZOS)


def ring(center: tuple[float, float], radius: float, width: float, start: float, end: float) -> list[tuple[float, float]]:
    """Part of a ring, in degrees clockwise from the top."""
    steps = max(2, round(abs(end - start)))
    angles = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
    outer = [(center[0] + radius * math.sin(a), center[1] - radius * math.cos(a)) for a in angles]
    inner = [(center[0] + (radius - width) * math.sin(a), center[1] - (radius - width) * math.cos(a)) for a in reversed(angles)]
    return outer + inner


def backdrop() -> Image.Image:
    """Night blue, with a road running to the horizon."""
    small = Image.new("RGB", SIZE, NIGHT)
    d = ImageDraw.Draw(small)
    for y in range(SIZE[1]):
        d.line((0, y, SIZE[0], y), fill=mix((9, 13, 22), NIGHT, abs(y - 190) / 260))
    return small


# ---- the dash ----------------------------------------------------------------------------

ARC, ARC_SIZE, ARC_BOX = (427, 402), 330, (204, 52, 650, 184)
SWEEP = 39.0                           # degrees each way for a full turn of the wheel
LIGHTS = [(187 + 48 * i, 14) for i in range(10)]
LIGHT_SIZE = (48, 28)
BARS = ((0x1312, 302, "CLUTCH", VIOLET), (0x1313, 427, "BRAKE", RED), (0x1314, 552, "THROTTLE", GREEN))
BAR_SIZE, BAR_TOP = (68, 180), 236


def slab(x: float, y: float, wide: float, high: float, lean: float) -> list[tuple[float, float]]:
    return [(x + lean, y), (x + wide + lean, y), (x + wide, y + high), (x, y + high)]


def dash_back(back: Image.Image) -> Image.Image:
    s = Sheet((0, 0, *SIZE), back)
    for side in (1, -1):
        def x(v: float) -> float:
            return v if side == 1 else SIZE[0] - v
        s.shape([(x(0), 96), (x(150), 96), (x(196), 150), (x(196), 480), (x(0), 480)], PANEL)
        edge = [(x(0), 96), (x(150), 96), (x(196), 150), (x(196), 480)]
        s.glow(lambda t, e=edge: t.draw().line(t.at(e), CYAN if side == 1 else VIOLET, 3 * BIG), 6, 0.55)
        s.draw().line(s.at(edge), mix(LINE, CYAN if side == 1 else VIOLET, 0.55), round(1.5 * BIG), joint="curve")
    for y, name in ((128, "STRENGTH"), (236, "PROFILE")):
        s.text((26, y), name, 14, DIM, "SemiBold", spaced=1.5)
    for y, name in ((128, "ROTATION"), (236, "FIRMWARE")):
        s.text((828, y), name, 14, DIM, "SemiBold", "rm", spaced=1.5)
    for y in (212, 320):
        s.draw().line(s.at([(26, y), (168, y)]), LINE, BIG)
        s.draw().line(s.at([(686, y), (828, y)]), LINE, BIG)
    s.text((26, 440), "OPEN", 20, TEXT, "ExtraBold", spaced=1)
    s.text((26, 461), "VELOCITY", 20, CYAN, "Light", spaced=1)
    s.text((828, 440), "RED LIGHT", 13, RED, "SemiBold", "rm", spaced=1)
    s.text((828, 460), "force at its limit", 13, DIM, "Medium", "rm")
    for _, x0, name, _ in BARS:
        s.text((x0, 438), name, 13, DIM, "SemiBold", "mm", spaced=1.5)
    return s.done()


def steering(back: Image.Image, part: float) -> Image.Image:
    """`part` from -1, full left, to 1."""
    s = Sheet(ARC_BOX, back)
    s.shape(ring(ARC, ARC_SIZE, 16, -SWEEP, SWEEP), (20, 27, 40))
    at = part * SWEEP
    for i in range(-10, 11):
        here = i * SWEEP / 10
        s.shape(ring(ARC, ARC_SIZE - 24, 14 if i % 5 == 0 else 7, here - 0.16, here + 0.16), DIM if i % 5 == 0 else LINE)
    near, far = mix(CYAN, VIOLET, 0.15), VIOLET
    if abs(at) > 0.4:
        pieces = max(1, round(abs(at) / 2))

        def sweep(t: Sheet) -> None:
            for k in range(pieces):
                t.shape(ring(ARC, ARC_SIZE, 16, at * k / pieces, at * (k + 1) / pieces + math.copysign(0.2, at)),
                        mix(near, far, abs(at) / SWEEP * k / pieces))
        s.glow(sweep, 9, 0.9)
        sweep(s)
    s.glow(lambda t: t.shape(ring(ARC, ARC_SIZE + 9, 34, at - 1.0, at + 1.0), TEXT), 6, 0.9)
    s.shape(ring(ARC, ARC_SIZE + 7, 30, at - 0.75, at + 0.75), TEXT)
    return s.done()


def light(back: Image.Image, where: tuple[int, int], color: Color | None) -> Image.Image:
    s = Sheet((*where, where[0] + LIGHT_SIZE[0], where[1] + LIGHT_SIZE[1]), back)
    body = slab(where[0] + 4, where[1] + 7, 32, 14, 7)
    if color:
        s.glow(lambda t: t.shape(body, color), 4, 0.9)
    s.shape(body, color or (22, 29, 43))
    return s.done()


def pedal(back: Image.Image, color: Color, x: int, part: float) -> Image.Image:
    left = x - BAR_SIZE[0] // 2
    s = Sheet((left, BAR_TOP, left + BAR_SIZE[0], BAR_TOP + BAR_SIZE[1]), back)
    rows, lit = 20, part * 20

    def row(i: int) -> list[tuple[float, float]]:
        return slab(left + 10, BAR_TOP + BAR_SIZE[1] - 12 - 8 * i, 42, 5.5, 4)
    for i in range(rows):
        s.shape(row(i), (20, 27, 40))

    def filled(t: Sheet) -> None:
        for i in range(rows):
            if lit > i:
                t.shape(row(i), mix((20, 27, 40) if t is s else (0, 0, 0), mix(mix(color, NIGHT, 0.45), color, i / rows * 1.3), lit - i))
    if lit > 0:
        s.glow(filled, 5, 0.6)
        filled(s)
    return s.done()


# ---- the menu ----------------------------------------------------------------------------

DIAL, DIAL_SIZE, DIAL_BOX = (600, 236), 142, (430, 70, 770, 390)


def menu_back(back: Image.Image, item: int) -> Image.Image:
    s = Sheet((0, 0, *SIZE), back)
    s.shape([(0, 0), (338, 0), (292, 480), (0, 480)], PANEL)
    color = ITEMS[item][4]
    edge = [(338, 0), (292, 480)]
    s.glow(lambda t: t.draw().line(t.at(edge), color, 4 * BIG), 7, 0.7)
    s.draw().line(s.at(edge), color, 2 * BIG)
    s.text((36, 44), "OPEN", 17, TEXT, "ExtraBold", spaced=1)
    s.text((94, 44), "VELOCITY", 17, CYAN, "Light", spaced=1)
    for i, (_, name, _, _, _) in enumerate(ITEMS):
        y = 100 + 50 * i
        if i == item:
            s.glow(lambda t, y=y: t.shape(slab(0, y - 18, 8, 36, 0), color), 6, 0.9)
            s.shape(slab(0, y - 18, 7, 36, 0), color)
            s.text((36, y), name, 28, TEXT, "Bold")
        else:
            s.text((36, y), name, 22, DIM, "Medium")
    s.text((600, 412), ITEMS[item][2], 21, TEXT, "Medium", "mm")
    for x, key, does in ((462, "\u2190 \u2192", "change"), (596, "A", "keep"), (702, "B", "back")):
        wide = s.text((x, 449), key, 17, color, "Bold")
        s.text((x + wide + 8, 449), does, 17, DIM, "Medium")
    return s.done()


def dial(back: Image.Image, color: Color, part: float | None, number: str, unit: str) -> Image.Image:
    """A ring that fills up around the number. No `part`: a whole ring, for what has no natural limit."""
    s = Sheet(DIAL_BOX, back)
    s.shape(ring(DIAL, DIAL_SIZE, 18, -135, 135), (22, 29, 43))
    for i in range(11):
        here = -135 + 27 * i
        s.shape(ring(DIAL, DIAL_SIZE - 26, 9 if i % 5 == 0 else 5, here - 0.5, here + 0.5), DIM if i % 5 == 0 else LINE)
    end = 135 if part is None else -135 + 270 * part
    if end > -135:
        pieces = max(1, round((end + 135) / 4))

        def sweep(t: Sheet) -> None:
            for k in range(pieces):
                a = -135 + (end + 135) * k / pieces
                t.shape(ring(DIAL, DIAL_SIZE, 18, a, a + (end + 135) / pieces + 0.3), mix(mix(color, NIGHT, 0.55), color, (a + 135) / 200))
        s.glow(sweep, 9, 0.75)
        sweep(s)
    if part is not None:
        s.glow(lambda t: t.shape(ring(DIAL, DIAL_SIZE + 5, 28, end - 1.4, end + 1.4), TEXT), 5, 0.8)
        s.shape(ring(DIAL, DIAL_SIZE + 4, 26, end - 1.1, end + 1.1), TEXT)
    if number:
        wide = font(84, "Bold").getlength(number) / BIG
        s.text((DIAL[0], DIAL[1]), number, 84, TEXT, "Bold", "mm")
        if unit:
            s.text((DIAL[0] + wide / 2 + 4, DIAL[1] + 12), unit, 30, color, "SemiBold", "lm")
    return s.done()


def profile_dial(back: Image.Image, chosen: int) -> Image.Image:
    s = Sheet(DIAL_BOX, back)
    color = VIOLET
    for i in range(4):
        x, y = DIAL[0] - 128 + 134 * (i % 2), DIAL[1] - 118 + 124 * (i // 2)
        box = slab(x, y, 112, 104, 12)
        if i == chosen:
            s.glow(lambda t, b=box: t.shape(b, color), 11, 0.8)
        s.shape(box, color if i == chosen else (22, 29, 43))
        s.text((x + 62, y + 52), str(i + 1), 62, TEXT if i == chosen else DIM, "Bold", "mm")
    return s.done()


# ---- putting it together -------------------------------------------------------------------

def jpeg(image: Image.Image, quality: int = 85) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality, subsampling=0, optimize=True)
    return out.getvalue()


def design() -> tuple[dict[int, Image.Image], dict[int, list[bytes]]]:
    """Our pictures by number, and the controls of each page we lay out anew."""
    pictures: dict[int, Image.Image] = {}
    pages: dict[int, list[bytes]] = {}

    def add(image: Image.Image) -> int:
        pictures[len(pictures)] = image
        return len(pictures) - 1

    def many(images: Iterable[Image.Image]) -> int:
        return [add(i) for i in images][0]

    def icon(vp: int, at: tuple[int, int], low: int, count: int, first: int) -> bytes:
        record = bytearray(dashboard.icon_record(vp, at, (low, low + count - 1), (first, first + count - 1), LIBRARY))
        record[0x15] = 1                        # no see-through color: each picture brings its own background
        return bytes(record)

    plain = backdrop()
    back = dash_back(plain)
    controls = [icon(ALWAYS, (0, 0), 0, 1, add(back)),
                icon(0x1311, ARC_BOX[:2], 2101, 92, many(steering(back, i / 45.5 - 1) for i in range(92)))]
    for vp, x, _, color in BARS:
        controls.append(icon(vp, (x - BAR_SIZE[0] // 2, BAR_TOP), 62, 100, many(pedal(back, color, x, i / 99) for i in range(100))))
    first = many(light(back, LIGHTS[0], c) for c in (None, RED, CYAN, AMBER))   # all ten stand on the same background
    controls += [icon(0x1035 + i, where, 25, 4, first) for i, where in enumerate(LIGHTS)]
    white, cyan = 0xEF9F, 0x06FF
    controls += [
        dashboard.text_record(0x1305, (26, 146), cyan, (26, 146, 130, 202), 4, font_dots=(26, 52)),
        dashboard.text_record(0x1004, (26, 254), white, (26, 254, 80, 310), 2, font_dots=(26, 52)),
        dashboard.text_record(0x130D, (712, 262), white, (712, 262, 842, 298), 8, font_dots=(16, 32)),
        # right-aligned, four figures, no decimals, 32 bits, as on the stock page (EV-247)
        dashboard.numeric_record(0x130B, (706, 148), cyan, 0, 26)[:0x10] + bytes((1, 4, 0, 1, 0)) + bytes(11),
    ]
    pages[7] = controls
    shared = None                               # one set of rings for everything from 0 to 100
    for i, (page, _, _, unit, color) in enumerate(ITEMS):
        back = menu_back(plain, i)
        controls = [icon(ALWAYS, (0, 0), 0, 1, add(back))]
        if page == 10:
            controls.append(icon(0x1336, DIAL_BOX[:2], 208, 4, many(profile_dial(back, n) for n in range(4))))
        elif page == 16:
            controls.append(icon(ALWAYS, DIAL_BOX[:2], 0, 1, add(dial(back, color, None, "", ""))))
            controls.append(dashboard.numeric_record(0x1355, (DIAL[0] - 80, DIAL[1] - 40), white, 0, 40)[:0x10]
                            + bytes((2, 4, 0, 0, 0)) + bytes(11))
        else:
            if page == 26:
                top, first = 10, many(dial(back, color, n / 10, str(10 * n), unit) for n in range(11))
            else:
                top = 100
                first = shared = many(dial(back, color, n / 100, str(n), unit) for n in range(101)) if shared is None else shared
            controls.append(icon(VALUES[page], DIAL_BOX[:2], 0, top + 1, first))
        pages[page] = controls
    return pictures, pages


def new_show(show: bytes, pages: dict[int, list[bytes]]) -> bytes:
    """The owner's page file with these pages replaced and every other page as it was."""
    parsed = dgus_catalog.parse_show(show)["pages"]
    old = [[show[c["offset"]:c["offset"] + 32] for c in p["controls"]] for p in parsed]
    if dashboard.encode_show(show, old) != show:
        raise ValueError("this page file isn't laid out like the ones we know")
    return dashboard.encode_show(show, [pages.get(i, records) for i, records in enumerate(old)])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--archive", type=Path, help="the owner's private firmware archive")
    parser.add_argument("--library", action="store_true", help="only our own pictures")
    args = parser.parse_args(argv)
    if not args.library and not args.archive:
        parser.error("name the archive, or ask for the --library alone")
    pictures, pages = design()
    args.out.mkdir(parents=True, exist_ok=True)
    library = dashboard.encode_library({n: (jpeg(i), *i.size) for n, i in pictures.items()})
    (args.out / f"{LIBRARY}_openvelocity.icl").write_bytes(library)
    print(f"{len(pictures)} pictures, {len(library)} bytes: {-(-len(library) // (256 * 1024))} slots from {LIBRARY} on")
    if args.library:
        return 0
    firmware = args.archive / "firmware"
    show, start = (firmware / "14ShowFile.bin").read_bytes(), (firmware / "22_Config.bin").read_bytes()
    used = {c["vp"] for p in dgus_catalog.parse_show(show)["pages"] for c in p["controls"]}
    if ALWAYS in used or any(start[2 * ALWAYS:2 * ALWAYS + 2]):
        parser.exit(1, f"variable {ALWAYS:#x} is in use in these files\n")
    (args.out / "14ShowFile.bin").write_bytes(new_show(show, pages))
    print("14ShowFile.bin: pages " + ", ".join(map(str, sorted(pages))) + " are ours. 22_Config.bin needs no change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
