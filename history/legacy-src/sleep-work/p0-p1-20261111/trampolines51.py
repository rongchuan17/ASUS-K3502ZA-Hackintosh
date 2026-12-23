#!/usr/bin/env python3
"""List the 0x6200 bank-trampoline table entries and all their callers."""
import re
import sys

data = open(sys.argv[1] if len(sys.argv) > 1 else 'ec-fw-ite.bin', 'rb').read()

def find_all(pat):
    out, s = [], 0
    while True:
        i = data.find(pat, s)
        if i < 0:
            return out
        out.append(i)
        s = i + 1

def bank(o):
    if o < 0x8000:
        return 'common'
    if o < 0x10000:
        return 'bank0'
    if o < 0x18000:
        return 'bank1'
    return 'bank2'

print('== 跳板表(0x6200-0x6340)与调用者')
tramp_list = []
for m in re.finditer(rb'\x90(..)\x41([\x00\x24\x36])', data[0x6200:0x6340]):
    toff = 0x6200 + m.start()
    tgt = (m.group(1)[0] << 8) | m.group(1)[1]
    tramp_list.append((toff, tgt))

for toff, tgt in sorted(tramp_list):
    hi, lo = (toff >> 8) & 0xFF, toff & 0xFF
    callers = []
    for op in (b'\x12', b'\x02'):
        for c in find_all(op + bytes([hi, lo])):
            callers.append((c, op.hex()))
    a10 = (toff >> 8) & 0x07
    for op, kind in ((bytes([0x01 | (a10 << 5), lo]), 'AJMP'),
                     (bytes([0x11 | (a10 << 5), lo]), 'ACALL')):
        for c in find_all(op):
            if ((c + 2) & 0xF800) == (toff & 0xF800):
                callers.append((c, kind))
    cs = ', '.join(f'{c:05X}({bank(c)})[{k}]' for c, k in callers) or '(无)'
    print(f'  0x{toff:04X} -> 0x{tgt:04X}  调用者: {cs}')
