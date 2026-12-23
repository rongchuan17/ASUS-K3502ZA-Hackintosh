"""Offline v2 format. No kernel, EFI, physical memory, or persistence backend."""
from dataclasses import dataclass
import struct
import uuid
import zlib

MAGIC = b"ASJRN002"
UNKNOWN = 0xFFFFFFFF
HEADER_BODY = struct.Struct("<8sII16s16s16sII")
RECORD_BODY = struct.Struct("<16s16s16sQIIQ")
CHECK = struct.Struct("<II")
HEADER_SIZE = HEADER_BODY.size + CHECK.size
RECORD_SIZE = RECORD_BODY.size + CHECK.size
MAX_CAPACITY = 1024
STAGES = {
    1: "armed", 2: "rtc_trace_returned", 3: "rtc_alarm_returned",
    4: "acpi_callback", 5: "legacy_before_sleep_enable", 6: "lowlevel_returned",
    7: "extended_before_sleep_enable", 8: "s0_dispatch", 9: "entry_error",
}
NEXT = {None: {1}, 1: {2}, 2: {3}, 3: {4}, 4: {5, 7, 8, 9},
        5: {6, 9}, 7: {6, 9}, 8: {6, 9}, 9: {6}, 6: set()}


@dataclass(frozen=True)
class Identity:
    case: str
    boot: str
    generation: str

    def packed(self):
        values = tuple(uuid.UUID(v).bytes for v in (self.case, self.boot, self.generation))
        if any(v == bytes(16) for v in values):
            raise ValueError("zero identity is not allowed")
        return values


def committed(body):
    crc = zlib.crc32(body)
    return body + CHECK.pack(crc, crc ^ 0xFFFFFFFF)


def valid_commit(block):
    crc, commit = CHECK.unpack_from(block, len(block) - CHECK.size)
    return crc == zlib.crc32(block[:-CHECK.size]) and commit == (crc ^ 0xFFFFFFFF)


def header(identity, capacity):
    if not 1 <= capacity <= MAX_CAPACITY:
        raise ValueError("invalid capacity")
    return committed(HEADER_BODY.pack(MAGIC, 2, HEADER_SIZE, *identity.packed(), RECORD_SIZE, capacity))


def record(identity, sequence, stage, state=None, aux=0):
    if sequence < 1 or stage not in STAGES:
        raise ValueError("invalid sequence or stage")
    return committed(RECORD_BODY.pack(*identity.packed(), sequence, stage,
                                     UNKNOWN if state is None else state, aux))


def decode(data, expected):
    """Return the valid prefix only. Expected identity must come from outside data."""
    packed = expected.packed()
    if len(data) < HEADER_SIZE or not valid_commit(data[:HEADER_SIZE]):
        raise ValueError("incomplete or corrupt header")
    magic, version, size, case, boot, generation, recsize, capacity = HEADER_BODY.unpack_from(data)
    if (magic, version, size, recsize) != (MAGIC, 2, HEADER_SIZE, RECORD_SIZE):
        raise ValueError("unsupported layout")
    if (case, boot, generation) != packed:
        raise ValueError("header identity mismatch")
    if not 1 <= capacity <= MAX_CAPACITY or len(data) > HEADER_SIZE + capacity * RECORD_SIZE:
        raise ValueError("invalid arena bounds")
    rows = []
    previous = None
    acpi = None
    reason = "arena_end"
    offset = HEADER_SIZE
    for sequence in range(1, capacity + 1):
        block = data[offset:offset + RECORD_SIZE]
        if not block or block == bytes(len(block)):
            reason = "empty_or_uncommitted_tail"
            break
        if len(block) != RECORD_SIZE or not valid_commit(block):
            reason = "torn_or_corrupt_tail"
            break
        c, b, g, seq, stage, state, aux = RECORD_BODY.unpack_from(block)
        if (c, b, g) != packed:
            reason = "record_identity_mismatch"
            break
        if seq != sequence:
            reason = "noncontiguous_sequence"
            break
        if stage not in NEXT.get(previous, set()):
            reason = "invalid_stage_transition"
            break
        if stage < 4:
            state_ok = state == UNKNOWN
        elif stage == 4:
            state_ok = 0 <= state <= 3
        else:
            state_ok = state == acpi and (stage not in (5, 7) or state != 0) and (stage != 8 or state == 0)
        if not state_ok:
            reason = "invalid_acpi_state"
            break
        if stage == 4:
            acpi = state
        rows.append({"sequence": seq, "stage": STAGES[stage],
                     "acpi_state": None if state == UNKNOWN else state, "aux": aux})
        previous = stage
        offset += RECORD_SIZE
    return {"records": rows, "stop_reason": reason, "untrusted_tail_bytes": len(data) - offset,
            "warning": "Valid bytes only. Missing events do not prove nonexecution; CRC is not authentication. No hardware persistence established."}
