#!/usr/bin/env python3
"""Offline decoder; no hardware access. Rejects incomplete/unknown buffer ABIs."""
import json
import struct
from pathlib import Path


def decode(data):
    if len(data) < 32:
        raise ValueError('image trace header truncated')
    header = struct.unpack_from('<8I', data)
    if header[:3] != (0x35494342, 1, 16) or header[4:7] != (1360, 256, 1024):
        raise ValueError('unknown image trace ABI')
    if len(data) != 32 + 16 * 1360:
        raise ValueError('image trace length mismatch')
    result = {'capacity': 16, 'reserved_count': header[3], 'records': []}
    for index in range(min(header[3], 16)):
        offset = 32 + index * 1360
        begin, phase, start = struct.unpack_from('<IIQ', data, offset)
        fields = struct.unpack_from('<12I', data, offset + 16)
        end_ns, commit, _ = struct.unpack_from('<QII', data, offset + 64)
        if begin != index + 1 or commit != begin:
            continue
        context = struct.unpack_from('<256I', data, offset + 336)
        pphwsp = struct.unpack_from('<64I', data, offset + 80)
        lris = []
        dw = 0
        while dw < len(context):
            value = context[dw]
            if value >> 23 == 0xA:  # MI_BATCH_BUFFER_END
                break
            if value >> 23 == 0x22:  # MI_LOAD_REGISTER_IMM
                length = (value & 0xff) + 2
                if length % 2 != 1 or dw + length > len(context):
                    lris.append({'dword': dw, 'invalid_length': length})
                    break
                lris.append({'dword': dw, 'header': hex(value),
                             'cs_mmio': bool(value & (1 << 19)),
                             'registers': [{'address': hex(context[j]),
                                            'value': hex(context[j+1])}
                                           for j in range(dw+1, dw+length, 2)]})
                dw += length
            else:
                dw += 1
        result['records'].append({
            'sequence': begin, 'phase': phase, 'tag': hex(fields[1]),
            'start_seconds': start / 1e9, 'end_seconds': end_ns / 1e9,
            'duration_ns': end_ns-start, 'context_id': fields[0],
            'descriptor': f'{fields[3]:08x}:{fields[2]:08x}',
            'memory_options_requested': hex(fields[4]), 'allocation_bytes': fields[5],
            'head_before': hex(fields[6]), 'tail_before': hex(fields[7]),
            'head_after': hex(fields[8]), 'tail_after': hex(fields[9]),
            'head_tail_changed_during_window': fields[6:8] != fields[8:10],
            'pphwsp_dword4_reported_head': hex(pphwsp[4]),
            'lri_blocks': lris,
            'pphwsp_dwords': [hex(x) for x in pphwsp],
            'context_dwords': [hex(x) for x in context],
        })
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    value = json.dumps(decode(args.trace.read_bytes()), ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(value + '\n')
    else:
        print(value)
