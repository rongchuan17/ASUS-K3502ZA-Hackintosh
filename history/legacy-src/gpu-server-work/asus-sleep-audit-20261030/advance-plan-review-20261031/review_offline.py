"""Read existing artifacts; write only this review's offline results. No hardware I/O."""
from pathlib import Path
import contextlib
import hashlib
import importlib.util
import io
import json
import runpy
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROTO = ROOT / "stage-journal-prototype"
spec = importlib.util.spec_from_file_location("journal", PROTO / "journal.py")
journal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal)
sys.modules["journal"] = journal

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    runpy.run_path(str(PROTO / "check_faults.py"), run_name="__main__")
original_checks = json.loads(buf.getvalue())

old_case = "11111111-1111-4111-8111-111111111111"
old_boot = "22222222-2222-4222-8222-222222222222"
new_case = "33333333-3333-4333-8333-333333333333"
new_boot = "44444444-4444-4444-8444-444444444444"
old_records = b"".join(journal.record(i, i, 3) for i in range(1, 7))
old_image = journal.header(old_case, old_boot) + old_records
# Model a reused buffer: new header and armed committed, old tail not erased.
reused = bytearray(old_image)
new_prefix = journal.header(new_case, new_boot) + journal.record(1, 1)
reused[:len(new_prefix)] = new_prefix
stale = journal.decode(bytes(reused), new_case, new_boot)
assert stale["records"][-1]["stage"] == "lowlevel_returned"
assert len(stale["records"]) == 6
gap = journal.decode(
    journal.header(new_case, new_boot)
    + journal.record(1, 1)
    + journal.record(99, 6, 3), new_case, new_boot
)
assert gap["records"][-1]["sequence"] == 99

audit = ROOT / "rtc-alarm-boundary-audit-20261031"
expected = json.loads((audit / "byte-verification.json").read_text())
view = ROOT / "capture-channel-audit/late-stage-20261031/AppleRTC-KC-view.macho"
data = view.read_bytes()
assert struct.unpack_from("<I", data)[0] == 0xFEEDFACF
segments = []
offset = 32
for _ in range(struct.unpack_from("<I", data, 16)[0]):
    command, length = struct.unpack_from("<II", data, offset)
    assert length >= 8
    if command == 0x19:
        vm, _, file_offset, file_size = struct.unpack_from("<QQQQ", data, offset + 24)
        segments.append((vm, file_offset, file_size))
    offset += length

def read_at(address, length):
    for vm, file_offset, file_size in segments:
        if vm <= address and address + length <= vm + file_size:
            start = file_offset + address - vm
            return data[start:start + length]
    raise ValueError(hex(address))

for check in expected["byte_checks"]:
    wanted = bytes.fromhex(check["bytes"])
    assert read_at(int(check["address"], 16), len(wanted)) == wanted
view_hash = hashlib.sha256(data).hexdigest()
assert view_hash == expected["view_sha256"]
# Day-alarm readback is masked; do not mistake register 0x0D for an unmasked compare.
assert read_at(0xFFFFFF8001C22FE8, 2) == bytes.fromhex("243f")

result = {
    "original_fault_checks": original_checks,
    "additional_witnesses": {
        "new_header_and_armed_with_previous_case_boot_tail": stale,
        "sequence_gap_accepted": gap,
        "interpretation": "Existing decoder accepts old records under a new valid header if a future backend reuses an uncleared buffer. This is an offline protocol counterexample, not observed hardware behavior."
    },
    "native_rtc": {
        "view_sha256": view_hash,
        "existing_byte_checks_reverified": len(expected["byte_checks"]),
        "extra_day_alarm_readback_mask": "and al, 0x3f at 0xffffff8001c22fe8",
        "failure_path_executed_proven": False
    },
    "input_sha256": {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [PROTO / "journal.py", PROTO / "check_faults.py", audit / "byte-verification.json"]
    },
    "hardware_backend_tested": False,
    "retention_proven": False,
    "power_actions": [],
    "physical_efi_writes": []
}
(HERE / "offline-review.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
print(json.dumps({
    "old_checks_pass": original_checks["fault_injections_passed"],
    "stale_tail_accepted": True,
    "sequence_gap_accepted": True,
    "rtc_checks_pass": len(expected["byte_checks"]) + 1,
    "hardware_tested": False
}))
