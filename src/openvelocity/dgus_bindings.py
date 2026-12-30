"""Report which DGUS icon references resolve in local ICL catalogs."""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import json
from pathlib import Path


def audit_icons(show, libraries):
    indexes = {number: (lib['slot_count'], sorted({entry['id'] for entry in lib['entries']}))
               for number, lib in libraries.items()}
    results = []
    for page in show['pages']:
        for control in page['controls']:
            kind = control['type']
            details = control.get('details', {})
            if kind not in (0, 2, 5) or 'icon_library' not in details:
                continue
            library = details['icon_library']
            endpoints = details['icon_bounds'] if kind == 0 else [details['icon_id']] * 2
            lo, hi = sorted(endpoints)
            request_count = hi - lo + 1
            row = {'page': page['index'], 'offset': control['offset'], 'library': library,
                   'endpoints_raw': endpoints, 'requested_count': request_count}
            if library not in indexes:
                row['status'] = 'no-library'
            else:
                slots, occupied = indexes[library]
                count = bisect_right(occupied, hi) - bisect_left(occupied, lo)
                row['populated_count'] = count
                row['status'] = ('outside-library' if lo < 0 or hi >= slots else
                                 'complete' if count == request_count else
                                 'empty-slot' if request_count == 1 else 'sparse-range')
            results.append(row)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('show_catalog', type=Path, help='JSON from dgus_catalog --details')
    parser.add_argument('--library', action='append', required=True, metavar='NUMBER=CATALOG_JSON')
    args = parser.parse_args()
    try:
        show = json.loads(args.show_catalog.read_text(encoding='utf-8'))['show']
        libraries = {}
        for spec in args.library:
            key, path = spec.split('=', 1)
            number = int(key, 0)
            if number in libraries or not 0 <= number <= 0xff:
                raise ValueError(f'invalid or duplicate library {key}')
            libraries[number] = json.loads(Path(path).read_text(encoding='utf-8'))
        results = audit_icons(show, libraries)
        print(json.dumps({'note': 'Static icon references only. Sparse ranges need not be runtime errors.',
                          'counts': Counter(row['status'] for row in results), 'references': results}, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
