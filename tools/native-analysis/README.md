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

For the PC/Xbox standard rim only, import the verified archive copy as a raw binary at zero, and seed disassembly at `0x462e` and `0x3ab4`. These are file offsets, not proof of final flash addresses. Keep vendor input and Ghidra output outside tracked files. See [the analysis report](../../docs/wheel-ui-analysis.md) for evidence and limits.
