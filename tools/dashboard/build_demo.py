#!/usr/bin/env python3
"""Build and validate a demo custom dashboard package (offline, no device writes).

Reads only the 16-byte format templates from the local archive and from the
background library extracted by openvelocity.tuner_assets. Outputs an
authored show file, initialization file and one-slot background library under
generated/firmware-ui/custom-dashboard/, validates them with the repository
parsers, and renders a human preview. Acceptance by the panel firmware itself
is not established here.

Needs Pillow: python -m pip install -e '.[dashboard]'
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

try:
    from PIL import Image, ImageDraw
except ModuleNotFoundError:
    raise SystemExit("build_demo needs Pillow: python -m pip install -e '.[dashboard]'")

from openvelocity import config, dashboard, dgus_catalog, dgus_icl, dgus_pages

EMBEDDED = Path('generated/firmware-ui/tuner-embedded')
OUT = Path('generated/firmware-ui/custom-dashboard')
WIDTH, HEIGHT = 854, 480
BG_ICON_VP = 0x1999
TEXT_VP, NUM_VP = 0x1400, 0x1410
TEXT_DEFAULT = b'OV READY'


def draw_background() -> 'Image.Image':
    im = Image.new('RGB', (WIDTH, HEIGHT), (12, 14, 18))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, WIDTH, 64), fill=(20, 60, 40))
    d.text((20, 22), 'OPENVELOCITY DEMO DASH', fill=(240, 240, 240))
    d.rectangle((40, 360, 320, 440), outline=(90, 200, 120), width=3)
    d.text((48, 330), 'MESSAGE', fill=(180, 220, 190))
    d.rectangle((600, 90, 820, 220), outline=(230, 180, 60), width=3)
    d.text((608, 62), 'TELEMETRY', fill=(240, 210, 140))
    d.line((0, 70, WIDTH, 70), fill=(40, 90, 60), width=2)
    return im


def read_template(path: Path) -> bytes:
    try:
        with path.open('rb') as handle:
            head = handle.read(16)
    except OSError as exc:
        raise SystemExit(f'cannot read format template: {exc}')
    if len(head) != 16:
        raise SystemExit(f'format template is shorter than 16 bytes: {path}')
    return head


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Build and validate a demo dashboard package (offline).')
    parser.add_argument('--archive', help='firmware archive; default: OPENVELOCITY_ARCHIVE or config.local.toml')
    parser.add_argument('--embedded', type=Path, default=EMBEDDED,
                        help='folder holding 16_bg.icl from openvelocity.tuner_assets')
    parser.add_argument('--out', type=Path, default=OUT, help='new folder to create for the package')
    args = parser.parse_args(argv)
    out = args.out
    if out.exists():
        parser.error(f'output folder already exists: {out}')
    archive = Path(config.resolve_archive(args.archive))
    show_template = read_template(archive / 'firmware' / '14ShowFile.bin')
    icl_template = read_template(args.embedded / '16_bg.icl')

    background = draw_background()
    buffer = io.BytesIO()
    background.save(buffer, 'JPEG', quality=90)
    jpeg = buffer.getvalue()

    page = [
        dashboard.icon_record(BG_ICON_VP, (1, 1), (0, 1), (0, 0), 16),
        dashboard.text_record(TEXT_VP, (48, 380), 0x9ef6, (48, 372, 312, 436), len(TEXT_DEFAULT)),
        dashboard.numeric_record(NUM_VP, (620, 120), 0xffe0, 0, 32),
    ]
    show = dashboard.encode_show(show_template, [page])
    init = dashboard.encode_init({TEXT_VP: TEXT_DEFAULT, NUM_VP: struct.pack('>H', 88)})
    icl = dashboard.encode_icl(icl_template, jpeg, WIDTH, HEIGHT)

    out.mkdir(parents=True, exist_ok=False)
    (out / '14ShowFile.bin').write_bytes(show)
    (out / '22_Config.bin').write_bytes(init)
    (out / '16_bg.icl').write_bytes(icl)

    parsed = dgus_catalog.parse_show(show, include_details=True)
    joined = dgus_catalog.text_defaults(parsed, init)
    catalog = dgus_icl.catalog(icl)
    pages = dgus_pages.page_inventory({'show': parsed, 'initialization': {'text_defaults': joined}})
    assert parsed['group_count'] == 1 and parsed['control_count'] == 3
    assert joined[0]['ascii_preview'] == TEXT_DEFAULT.decode()
    assert catalog['entries'][0]['width'] == WIDTH and catalog['entries'][0]['height'] == HEIGHT
    assert pages['pages'][0]['backgrounds'][0]['icon_bounds'] == [0, 0]

    # A human preview of what the panel would show if the package were accepted.
    preview = background.copy()
    d = ImageDraw.Draw(preview)
    d.rectangle((48, 372, 312, 436), outline=(0, 255, 128), width=2)
    d.text((56, 396), TEXT_DEFAULT.decode(), fill=(160, 255, 190))
    d.rectangle((620, 120, 796, 156), outline=(255, 220, 80), width=2)
    d.text((628, 130), '00088', fill=(255, 230, 120))
    preview.save(out / 'preview.png')

    report = {'show_sha256': hashlib.sha256(show).hexdigest(),
              'init_sha256': hashlib.sha256(init).hexdigest(),
              'icl_sha256': hashlib.sha256(icl).hexdigest(),
              'sizes': {'show': len(show), 'init': len(init), 'icl': len(icl)},
              'text_default': joined[0]['ascii_preview'],
              'validated_by': ['dgus_catalog', 'dgus_icl', 'dgus_pages', 'text_defaults']}
    (out / 'build-report.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
