"""Exercise only the actual pure decode function, never the capture CLI."""
from pathlib import Path
import ast
import hashlib
import json
import struct

p = Path(__file__).resolve().parent
tree = ast.parse((p/'capture.py').read_text())
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'decode')
scope = {'hashlib': hashlib, 'struct': struct}
exec(compile(ast.Module(body=[fn], type_ignores=[]), 'capture.py:decode-only', 'exec'), scope)
decode = scope['decode']


def fixture(n):
    b = bytearray(5152)
    struct.pack_into('<8I', b, 0, 0x32505341, 2, 128, n, 40, 0, 0, 0)
    for s in range(max(1, n-127), n+1):
        struct.pack_into('<IIQ6I', b, 32+((s-1) % 128)*40, s, 50, s*100, 0, 2, 4, 1, s, 0)
    return b


tests = 0
assert decode(bytes(fixture(0)))['events'] == []; tests += 1
r = decode(bytes(fixture(1))); assert len(r['events']) == 1 and not r['missing_committed_sequences']; tests += 1
r = decode(bytes(fixture(129))); assert [e['sequence'] for e in r['events']] == list(range(2,130)); tests += 1
b = fixture(1); struct.pack_into('<I', b, 32+32, 0)
r = decode(bytes(b)); assert r['rejected_slots'] == [0] and r['missing_committed_sequences'] == [1]; tests += 1
b = fixture(1); b[32:] = bytes(5120)
assert decode(bytes(b))['missing_committed_sequences'] == [1]; tests += 1
b = fixture(2); b[32:72], b[72:112] = b[72:112], b[32:72]
assert decode(bytes(b))['rejected_slots'] == [0,1]; tests += 1
for offset, value in [(0,0),(4,3),(8,127),(16,39),(20,1),(12,0xfffffe00)]:
    b = fixture(1); struct.pack_into('<I',b,offset,value)
    try: decode(bytes(b))
    except ValueError: pass
    else: raise AssertionError((offset,value))
    tests += 1
try: decode(bytes(5151))
except ValueError: pass
else: raise AssertionError('truncation accepted')
tests += 1
result = {'passed': tests, 'hardware_calls': 0, 'power_actions': [],
          'scope': 'actual decoder only: committed tags, missing records, ring slot reuse and malformed headers'}
(p/'decoder-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
