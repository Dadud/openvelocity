# QingKe Xwchc in Ghidra

Run from the repository root in Windows Git Bash with a disposable Ghidra 12.2 installation and JDK 25:

```sh
python tools/native-analysis/build_qingke_language.py "$GHIDRA_DIR" "$JDK_DIR"
export JAVA_HOME="$JDK_DIR"
export PATH="$JDK_DIR/bin:$PATH"
mkdir -p generated/qingke-smoke
python -c "from pathlib import Path; Path('generated/qingke-smoke/vectors.bin').write_bytes(bytes.fromhex('c030 4a31 00a0 a2a4 9087 b087 d087 f087'))"
"$GHIDRA_DIR/support/analyzeHeadless.bat" generated/qingke-smoke Smoke \
    -import generated/qingke-smoke/vectors.bin -loader BinaryLoader \
    -processor RISCV:LE:32:QingKe-xwchc -noanalysis \
    -scriptPath tools/native-analysis -postScript CheckQingKe.java -deleteProject
```

Require `VERIFIED 8 QingKe instructions and p-code widths` in the log. The fixture checks the eight Xwchc operations, not the entirety of the vendor ISA. The overlay displaces four conflicting compressed floating-point constructors and uses the integer ABI. Use the stock language separately for other targets unless their encoding is established.

For the PC/Xbox standard rim only, import the verified archive as a raw binary with `-loader-baseAddr 0x8000`, and seed disassembly at linked addresses `0xc62e` and `0xbab4` (file offsets `0x462e` and `0x3ab4`). This is the corroborated link base, not a full flash layout or a write target. For the rebased standard rim project, run `RecoverRimSampler.java` with `-readOnly -noanalysis -scriptPath tools/native-analysis -postScript RecoverRimSampler.java generated/sampler.c`. Require `SAMPLER_OK` in the headless log. The script checks the image layout and adds only the switch targets found in the local table; use this only on the verified archive image. Keep vendor input and Ghidra output outside tracked files. See [the analysis report](../../docs/wheel-ui-analysis.md) for evidence and limits.

## Function lists

`MapImage.java` finds the functions of a whole program and exports them; `functions.py` turns that into the lists in
[docs/firmware/functions](../../docs/firmware/functions/README.md) and compares two builds. The export holds vendor code, so keep it in
`generated/`. `ram.bin` is what the start-up code leaves in RAM at `0x20000000`; an empty file works, with fewer functions found.

```sh
analyzeHeadless generated/ghidra Map -import main.bin -loader BinaryLoader -loader-baseAddr 0x08010000 \
    -processor ARM:LE:32:Cortex -noanalysis -scriptPath tools/native-analysis \
    -postScript MapImage.java generated/main arm ram.bin
python tools/native-analysis/functions.py list generated/main main.bin 08010000 arm --names docs/firmware/functions/main.tsv
python tools/native-analysis/functions.py compare generated/main main.bin generated/ps5 ps5.bin 08010000 arm
```

| Program | Base | For the RISC-V ones: `MapImage.java OUT rv ram.bin GP ENTRY` |
|---|---|---|
| Main, panel, pedals, shifter, embedded pedals | `08010000` | |
| Motor | `08006000` | |
| Pedals loader | `08000000` | |
| Radio | `1000` | gp `0x20003848`, entry `0x4004` |
| Rim, F1 rim | `8000` | gp `0x20000af8`, `0x20000938` |
