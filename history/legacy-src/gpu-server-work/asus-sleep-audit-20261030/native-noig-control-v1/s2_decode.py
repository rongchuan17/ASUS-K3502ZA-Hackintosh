"""Unchanged committed S2 decoder from short-return capture; already fixture qualified."""
import hashlib
import struct

def decode(data):
    if not isinstance(data, bytes) or len(data) != 5152:
        raise ValueError('S2 size/type mismatch')
    magic, version, capacity, sequence, stride, *reserved = struct.unpack_from('<8I', data)
    if (magic, version, capacity, stride) != (0x32505341, 2, 128, 40) or any(reserved):
        raise ValueError('S2 header mismatch')
    if sequence >= 0xfffffe00:
        raise ValueError('S2 sequence near wrap; no across-wrap inference')
    events = []
    rejected = []
    for slot in range(capacity):
        begin, event, ns, fb, power, life, detail, end, reserved = struct.unpack_from('<IIQ6I', data, 32+slot*40)
        if not begin and not end:
            continue
        if begin != end or not begin or begin > sequence or sequence-begin >= capacity or (begin-1) % capacity != slot or reserved:
            rejected.append(slot)
            continue
        events.append({'sequence': begin, 'event': event, 'uptime_ns': ns,
                       'fb_index': fb, 'power': power, 'lifecycle': life, 'detail': detail})
    events.sort(key=lambda e: e['sequence'])
    if len({e['sequence'] for e in events}) != len(events):
        raise ValueError('duplicate committed sequence')
    present = {e['sequence'] for e in events}
    missing = [s for s in range(max(1, sequence-capacity+1), sequence+1) if s not in present]
    return {'next': sequence, 'events': events, 'rejected_slots': rejected,
            'missing_committed_sequences': missing,
            'sha256': hashlib.sha256(data).hexdigest()}
