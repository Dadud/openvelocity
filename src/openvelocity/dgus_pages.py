"""Per-page inventory joining show controls with their text defaults."""
import argparse
from collections import Counter
import json
from pathlib import Path

from openvelocity.dgus_catalog import _TYPE_NAMES as _FALLBACK_NAMES

_BACKGROUND_LIBRARY = 16
_TEXT_TYPE = 17
_NUMERIC_TYPE = 16
_SPECIAL_TYPES = (0, 2, 4, 5)


def page_inventory(catalog: dict) -> dict:
    show = catalog['show']
    names = {int(key, 0) if isinstance(key, str) else int(key): value
             for key, value in show.get('known_type_names', {}).items()}
    names = {**_FALLBACK_NAMES, **names}
    previews = {row['vp']: row.get('ascii_preview')
                for row in catalog.get('initialization', {}).get('text_defaults', [])}
    totals = Counter()
    pages = []
    for page in show['pages']:
        backgrounds, texts, numerics, unclassified, specials = [], [], [], [], []
        counts = Counter()
        for control in page['controls']:
            kind = control['type']
            counts[names.get(kind, f'unknown({kind})')] += 1
            details = control.get('details', {})
            if kind == 0 and details.get('icon_library') == _BACKGROUND_LIBRARY:
                backgrounds.append({'vp': control['vp'], 'offset': control['offset'],
                                    'icon_bounds': details.get('icon_bounds')})
            elif kind == _TEXT_TYPE:
                texts.append({'vp': control['vp'], 'offset': control['offset'],
                              'box': details.get('box'),
                              'text_length_bytes': details.get('text_length_bytes'),
                              'ascii_preview': previews.get(control['vp'])})
            elif kind == _NUMERIC_TYPE:
                numerics.append({'vp': control['vp'], 'offset': control['offset'],
                                 'origin': details.get('origin'),
                                 'color_rgb565': details.get('color_rgb565'),
                                 'font_id': details.get('font_id'),
                                 'font_x_dots': details.get('font_x_dots')})
            elif kind not in _SPECIAL_TYPES:
                unclassified.append({'type': names.get(kind, f'unknown({kind})'),
                                     'vp': control['vp'], 'offset': control['offset']})
            else:
                specials.append({'type': names.get(kind, f'unknown({kind})'),
                                 'vp': control['vp'], 'offset': control['offset'], **details})
        totals.update(counts)
        pages.append({'index': page['index'], 'offset': page['offset'], 'widgets': dict(counts),
                      'backgrounds': backgrounds, 'texts': texts, 'numerics': numerics,
                      'specials': specials, 'unclassified': unclassified})
    return {'type_totals': dict(totals), 'pages': pages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog', type=Path, help='JSON from dgus_catalog --details')
    args = parser.parse_args()
    try:
        catalog = json.loads(args.catalog.read_text(encoding='utf-8'))
        print(json.dumps(page_inventory(catalog), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
