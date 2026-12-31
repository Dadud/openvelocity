"""Install a separate QingKe language alongside the untouched stock languages in a lab Ghidra copy."""
import argparse
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ghidra', type=Path)
    parser.add_argument('jdk', type=Path)
    args = parser.parse_args()
    ghidra = args.ghidra.resolve()
    lang = ghidra / 'Ghidra/Processors/RISCV/data/languages'
    # Remove precisely the four generic double-precision constructors that
    # overlap the regular Xwchc encodings, only in the derived include.
    source = (lang / 'riscv.rvc.sinc').read_text(encoding='utf-8')
    compact, n = re.subn(r'^:c\.(?:fldsp|fsdsp|fld|fsd)\b[^\n]*\n\{[^}]*\}\n', '', source, flags=re.M)
    if n != 4:
        raise SystemExit(f'Unexpected Ghidra RVC source: expected four overlapping constructors, found {n}')
    def derived(src, before, after):
        text = (lang / src).read_text(encoding='utf-8')
        if text.count(before) != 1:
            raise SystemExit(f'Unexpected Ghidra include structure in {src}')
        return text.replace(before, after)

    instr = derived('riscv.instr.sinc', '@include "riscv.rvc.sinc"',
                    '@include "qingke-rvc.sinc"\n@include "qingke-xwchc.sinc"')
    spec = derived('riscv.ilp32d.slaspec', '@include "riscv.instr.sinc"', '@include "qingke-instr.sinc"')
    jdk = args.jdk.resolve()
    env = dict(os.environ, JAVA_HOME=str(jdk), PATH=str(jdk / 'bin') + os.pathsep + os.environ['PATH'])
    for name, text in [('qingke-rvc.sinc', compact), ('qingke-instr.sinc', instr),
                       ('qingke.slaspec', spec),
                       ('qingke-xwchc.sinc', (ROOT / 'qingke-xwchc.sinc').read_text(encoding='utf-8'))]:
        (lang / name).write_text(text, encoding='utf-8')
    sleigh = 'support/sleigh.bat' if os.name == 'nt' else 'support/sleigh'
    subprocess.run([str(ghidra / sleigh), str(lang / 'qingke.slaspec')], env=env,
                   check=True, timeout=90)
    if not (lang / 'qingke.sla').is_file():
        raise SystemExit('SLEIGH did not produce a language binary')
    (lang / 'qingke.ldefs').write_text('''<?xml version="1.0" encoding="UTF-8"?>
<language_definitions>
  <language processor="RISCV" endian="little" size="32" variant="QingKe-xwchc"
            version="1.0" slafile="qingke.sla" processorspec="RV32.pspec" id="RISCV:LE:32:QingKe-xwchc">
    <description>RISC-V 32 with QingKe Xwchc overlay</description>
    <compiler name="gcc" spec="riscv32.cspec" id="gcc"/>
  </language>
</language_definitions>
''', encoding='utf-8')
    print('Installed RISCV:LE:32:QingKe-xwchc in', ghidra)


if __name__ == '__main__':
    main()
