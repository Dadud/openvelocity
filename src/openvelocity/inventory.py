"""Offline inventory and verification of the private firmware archive.

Parses the archive's MANIFEST.txt (md5 / sha256 / size / filename, one file per
line), re-hashes every file on disk, and reports verified/missing/mismatch.
Also builds a machine-readable component inventory (versions, sidecars, variant
applicability). Pure stdlib. Never writes to the archive.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

MANIFEST_NAME = "MANIFEST.txt"
FIRMWARE_DIRNAME = "firmware"

# Manifest line format produced by the archive tooling:
# <md5hex32>  <sha256hex64>  <size right-aligned to 9>  <filename>
_MANIFEST_LINE = re.compile(
    r"^(?P<md5>[0-9a-f]{32})\s+(?P<sha256>[0-9a-f]{64})\s+(?P<size>\d+)\s+(?P<name>\S+)$"
)

# payload name -> (component, variant, md5-sidecar, version-file)
COMPONENTS = {
    "VelocityOneTuner_Firmware.bin": ("base_system", "pc", "VelocityOneTuner_Firmware_MD5.bin", "VelocityOneTuner_Firmware_Version.bin"),
    "VelocityOneTuner_Wheel_Firmware.bin": ("rim", "pc", None, "VelocityOneTuner_Wheel_Version.bin"),
    "VelocityOneTuner_Pedals_Firmware.bin": ("pedals", "pc", "VelocityOneTuner_Pedals_MD5.bin", "VelocityOneTuner_Pedals_Version.bin"),
    "VelocityOneTuner_Shift_Firmware.bin": ("shifter", "pc", "VelocityOneTuner_Shift_MD5.bin", "VelocityOneTuner_Shift_Version.bin"),
    "14ShowFile.bin": ("rmd_display_ui", "pc", None, None),
    "22_Config.bin": ("rmd_display_ui", "pc", "22_Config_MD5.bin", None),
    "tb_v1_f1_pan_firmware.bin": ("f1_addon", "pc", None, "tb_v1_f1_pan_version.bin"),
}
_VERSION_FILES = {
    "VelocityOneTuner_Firmware_Version.bin": ("base_system", "pc"),
    "VelocityOneTuner_UI_Version.bin": ("rmd_display_ui", "pc"),
    "VelocityOneTuner_Wheel_Version.bin": ("rim", "pc"),
    "VelocityOneTuner_Pedals_Version.bin": ("pedals", "pc"),
    "VelocityOneTuner_Shift_Version.bin": ("shifter", "pc"),
    "Race_Connect_Version.bin": ("companion_app", "pc"),
    "tb_v1_f1_pan_version.bin": ("f1_addon", "pc"),
}


def _ps5_name(pc_name: str) -> str:
    return "ps5__" + pc_name


def load_manifest(archive: str | Path) -> tuple[dict[str, dict], list[str]]:
    """Parse MANIFEST.txt -> ({name: {md5, sha256, size}}, parse_errors)."""
    path = Path(archive) / MANIFEST_NAME
    entries: dict[str, dict] = {}
    errors: list[str] = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _MANIFEST_LINE.match(line)
        if not m:
            errors.append(f"line {lineno}: unparseable: {line[:80]}")
            continue
        entries[m.group("name")] = {
            "md5": m.group("md5"),
            "sha256": m.group("sha256"),
            "size": int(m.group("size")),
        }
    return entries, errors


def _hash_file(path: Path) -> tuple[str, str]:
    md5, sha = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest(), sha.hexdigest()


def verify_archive(archive: str | Path) -> dict:
    """Re-hash every manifest entry against the on-disk firmware/ tree."""
    entries, parse_errors = load_manifest(archive)
    fw = Path(archive) / FIRMWARE_DIRNAME
    report = {
        "archive": str(archive),
        "parse_errors": parse_errors,
        "verified": [],
        "missing": [],
        "mismatch": [],
        "extra_on_disk": [],
    }
    on_disk = {p.name for p in fw.iterdir()} if fw.is_dir() else set()
    for name, want in sorted(entries.items()):
        f = fw / name
        if not f.is_file():
            report["missing"].append(name)
            continue
        md5, sha = _hash_file(f)
        actual_size = f.stat().st_size
        problems = []
        if md5 != want["md5"]:
            problems.append("md5")
        if sha != want["sha256"]:
            problems.append("sha256")
        if actual_size != want["size"]:
            problems.append("size")
        if problems:
            report["mismatch"].append({"name": name, "fields": problems})
        else:
            report["verified"].append(name)
    report["extra_on_disk"] = sorted(on_disk - set(entries))
    report["ok"] = not (report["missing"] or report["mismatch"] or parse_errors)
    return report


def _render_version(raw: str) -> str:
    """Interpretation of vendor version-marker text. 3-digit numerics are rendered
    M.mm (e.g. '192' -> '1.92'); anything else is passed through verbatim.
    Rendering rule is an inference, not vendor-documented (see docs/evidence.tsv)."""
    s = raw.strip().strip("\r\n")
    if re.fullmatch(r"\d{3}", s):
        n = int(s)
        return f"{n // 100}.{n % 100:02d}"
    return s


def read_versions(archive: str | Path) -> dict[str, dict]:
    """Read *_Version.bin text markers -> {component: {raw, rendered, variant}}."""
    fw = Path(archive) / FIRMWARE_DIRNAME
    out: dict[str, dict] = {}
    for fname, (component, variant) in _VERSION_FILES.items():
        f = fw / fname
        if not f.is_file():
            continue
        raw = f.read_bytes().decode("ascii", errors="replace")
        out[component] = {
            "variant": variant,
            "raw": raw.strip(),
            "rendered": _render_version(raw),
            "source": fname,
        }
    return out


def sidecar_status(archive: str | Path) -> dict[str, bool]:
    entries, _ = load_manifest(archive)
    return {name: (sidecar in entries) for name, (_, _, sidecar, _) in COMPONENTS.items()}


def build_inventory(archive: str | Path) -> dict:
    """Machine-readable inventory: hashes from the (already verified) manifest,
    versions from markers, sidecar availability, variant applicability."""
    entries, parse_errors = load_manifest(archive)
    versions = read_versions(archive)
    components: dict[str, dict] = {}
    for payload, (component, variant, sidecar, _vf) in COMPONENTS.items():
        entry = entries.get(payload)
        components.setdefault(component, {"variant": variant, "payloads": [], "md5_sidecar": None})
        if entry is not None:
            components[component]["payloads"].append(
                {"file": payload, "size": entry["size"], "sha256": entry["sha256"]}
            )
        if sidecar:
            components[component]["md5_sidecar"] = {
                "file": sidecar,
                "present": sidecar in entries,
            }
        if component in versions:
            components[component]["version"] = versions[component]
    for comp, ver in versions.items():
        components.setdefault(comp, {"variant": ver["variant"], "payloads": [], "md5_sidecar": None})
        components[comp].setdefault("version", ver)
    # PS5 variant copies
    ps5 = []
    for name, entry in sorted(entries.items()):
        if name.startswith("ps5__"):
            pc = name[len("ps5__"):]
            comp, _, _, _ = COMPONENTS.get(pc, (None, None, None, None))
            ps5.append(
                {
                    "file": name,
                    "pc_counterpart": pc,
                    "component": comp,
                    "size": entry["size"],
                    "sha256": entry["sha256"],
                    "identical_to_pc": _identical_to_pc(archive, name, pc),
                }
            )
    return {
        "archive": str(archive),
        "manifest_ok": not parse_errors,
        "components": components,
        "ps5_variant": ps5,
        "confidence_notes": {
            "versions": "rendered from plain-text markers; rendering rule inferred",
            "component_mapping": "payload->component mapping inferred from Tuner app strings; exact MCU targeting unverified",
        },
    }


def _identical_to_pc(archive: str | Path, ps5_name: str, pc_name: str) -> bool | None:
    fw = Path(archive) / FIRMWARE_DIRNAME
    a, b = fw / ps5_name, fw / pc_name
    if not (a.is_file() and b.is_file()):
        return None
    if a.stat().st_size != b.stat().st_size:
        return False
    return hashlib.sha256(a.read_bytes()).hexdigest() == hashlib.sha256(b.read_bytes()).hexdigest()
