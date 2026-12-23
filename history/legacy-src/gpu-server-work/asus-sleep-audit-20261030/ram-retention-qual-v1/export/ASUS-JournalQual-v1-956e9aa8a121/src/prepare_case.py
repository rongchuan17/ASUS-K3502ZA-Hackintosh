"""Create one fixed, single-use qualification identity. Does not touch EFI volumes."""
from pathlib import Path
import json
import uuid

root = Path(__file__).resolve().parent
path = root / "case.json"
if path.exists():
    case = json.loads(path.read_text())
else:
    value = uuid.uuid4()
    case = {"case_uuid": str(value), "seed_file": f"ASUS-JQ-{value.hex[:12]}-SEED.bin",
            "read_file": f"ASUS-JQ-{value.hex[:12]}-READ.bin", "single_use": True}
    path.write_text(json.dumps(case, indent=2) + "\n")
value = uuid.UUID(case["case_uuid"])
f = value.fields
guid = "{0x%08x,0x%04x,0x%04x,{%s}}" % (f[0], f[1], f[2], ",".join(f"0x{x:02x}" for x in value.bytes[8:]))
text = "/* Fixed qualification case; not an OS boot UUID or journal identity. */\n"
text += "static const uint8_t case_id[16]={" + ",".join(f"0x{x:02x}" for x in value.bytes) + "};\n"
text += f"static Guid session_guid={guid};\n"
text += f'#define Q_SEED_NAME u"\\\\{case["seed_file"]}"\n'
text += f'#define Q_READ_NAME u"\\\\{case["read_file"]}"\n'
(root / "case.h").write_text(text)
print(json.dumps(case))
