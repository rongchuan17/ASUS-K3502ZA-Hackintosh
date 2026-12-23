"""Decode copied qualification output only. No firmware or physical memory access."""
from pathlib import Path
import argparse
import json
import struct
import uuid
import zlib

DESC = struct.Struct("<8sII16sQIIIIII")
REPORT = struct.Struct("<8sII16s64sIIQQQQIIIIQ4096sII")
OUTCOMES = {1: "invalid_descriptor", 2: "map_rejected", 3: "claim_failed", 4: "postclaim_map_rejected",
            5: "readback_match", 6: "readback_mismatch", 7: "release_failed", 8: "same_uefi_session"}


def pattern(identity):
    ident = uuid.UUID(identity).bytes
    x = 0x6A09E667
    data = bytearray()
    for i in range(4096):
        x ^= ident[i & 15]
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        data.append(x & 255)
    data[:32] = struct.pack("<8sII16s", b"ASJQPG01", 1, 4096, ident)
    return bytes(data)


def committed(data):
    crc, commit = struct.unpack_from("<II", data, len(data) - 8)
    return crc == zlib.crc32(data[:-8]) and commit == (crc ^ 0xFFFFFFFF)


def decode(data, identity):
    if len(data) != REPORT.size or not committed(data):
        raise ValueError("incomplete/corrupt report")
    (magic, version, size, case, descriptor, outcome, flags, map_status, allocation_status,
     free_status, allocated, gate, first_bad, observed_crc, memory_type, attributes, page, _, _) = REPORT.unpack(data)
    if (magic, version, size, case) != (b"ASJQRD01", 1, REPORT.size, uuid.UUID(identity).bytes):
        raise ValueError("report identity/layout mismatch")
    if outcome not in OUTCOMES or flags & ~15:
        raise ValueError("unsupported outcome/flags")
    (dm, dv, ds, dc, address, page_size, line, page_crc, reserved, _, _) = DESC.unpack(descriptor)
    desc_valid = committed(descriptor) and (dm, dv, ds, dc, page_size, reserved) == (
        b"ASJQSD01", 1, DESC.size, case, 4096, 0)
    desc_valid = desc_valid and 0x1000000 <= address <= 0x100000000 - 4096 and address % 4096 == 0
    desc_valid = desc_valid and 16 <= line <= 256 and line & (line - 1) == 0
    desc_valid = desc_valid and page_crc == zlib.crc32(pattern(identity))
    if outcome == 5:
        if not (desc_valid and flags == 15 and map_status == allocation_status == free_status == gate == 0
                and allocated == address and first_bad == 0xFFFFFFFF and page == pattern(identity)
                and observed_crc == page_crc and memory_type == 7 and attributes & 8
                and not attributes & (0x8000000000000000 | 0x2000 | 0x20000)):
            raise ValueError("contradictory success report")
    return {"case_uuid": identity, "outcome": OUTCOMES[outcome], "flags": flags,
            "descriptor_valid": desc_valid, "address": hex(address), "gate": gate,
            "map_status": hex(map_status), "allocation_status": hex(allocation_status), "free_status": hex(free_status),
            "first_bad_offset": None if first_bad == 0xFFFFFFFF else first_bad,
            "physical_read_reported": bool(flags & 2), "normal_restart_route_confirmed": False,
            "failure_reset_retention_verified": False, "sleep_success": False,
            "warning": "Byte-level result only. Confirm the manual boot/restart route separately. A mismatch does not distinguish firmware clearing from allocator clearing. CRC is not authentication."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--case", type=Path, default=Path(__file__).with_name("case.json"))
    args = parser.parse_args()
    case = json.loads(args.case.read_text())
    if args.report.name != case["read_file"]:
        raise SystemExit("unexpected report filename")
    print(json.dumps(decode(args.report.read_bytes(), case["case_uuid"]), ensure_ascii=False, indent=2))
