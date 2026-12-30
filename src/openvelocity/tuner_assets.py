"""Extract the named RMD data resources from a locally supplied Tuner assembly."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from .dgus_catalog import parse_initialization, parse_show

RESOURCE_NAMES = {f'assets/images/{name}': name for name in
                  ('14showfile.bin', '22_config.bin', '16_bg.icl', '23_icon.icl')}


def select_assets(entries):
    selected = {}
    for name, data in entries:
        key = RESOURCE_NAMES.get(str(name))
        if key is None:
            continue
        if key in selected:
            raise ValueError(f'duplicate resource: {name}')
        if not isinstance(data, bytes):
            raise ValueError(f'not a binary resource: {name}')
        selected[key] = data
    missing = RESOURCE_NAMES.values() - selected.keys()
    if missing:
        raise ValueError(f'missing resources: {", ".join(sorted(missing))}')
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembly', type=Path)
    parser.add_argument('output', type=Path, help='new local directory; keep extracted assets out of git')
    args = parser.parse_args()
    try:
        import dnfile
        source = args.assembly.read_bytes()
        pe = dnfile.dnPE(data=source)
        if pe.net is None:
            raise ValueError('not a managed assembly')
        assets = select_assets((item.name, item.value)
                               for resource in pe.net.resources
                               if str(resource.name) == 'VelocityOneTuner.g.resources'
                               for item in getattr(resource.data, 'entries', ()))
        show = parse_show(assets['14showfile.bin'])
        parse_initialization(assets['22_config.bin'])
        for name in ('16_bg.icl', '23_icon.icl'):
            if not assets[name].startswith(b'DGUS_3'):
                raise ValueError(f'unexpected icon library marker: {name}')
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in assets.items():
            (args.output / name).write_bytes(data)
        report = {'assembly_sha256': sha256(source).hexdigest(),
                  'files': {name: {'size': len(data), 'sha256': sha256(data).hexdigest()}
                            for name, data in sorted(assets.items())},
                  'show_groups': show['group_count'], 'show_controls': show['control_count']}
        (args.output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))
    except ImportError:
        parser.exit(1, 'Install OpenVelocity with its dotnet extra to extract managed resources.\n')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
