import importlib.util
import json
import pathlib

spec = importlib.util.spec_from_file_location(
    "rc", str(pathlib.Path(__file__).resolve().parent / "read_caps.py")
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

paths = m.hid_device_paths(0x10F5, 0x7077)
print("paths:", len(paths))
out = []
for p in paths:
    caps = m.query_caps(p)
    print(json.dumps(caps, indent=1))
    desc = m.read_descriptor(p)
    d2 = {k: v for k, v in desc.items() if k != "descriptor_hex"}
    print(json.dumps(d2, indent=1))
    if "descriptor_hex" in desc:
        print("hex head:", desc["descriptor_hex"][:300])
    preparsed = m.read_preparsed_blob(p)
    print(json.dumps(preparsed, indent=1))
    out.append({"caps": caps, "descriptor": desc, "preparsed": preparsed})
pathlib.Path("generated/hid_wheel.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("wrote generated/hid_wheel.json")
