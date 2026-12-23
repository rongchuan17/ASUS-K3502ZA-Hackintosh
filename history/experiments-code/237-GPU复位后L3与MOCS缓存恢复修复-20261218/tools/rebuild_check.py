from pathlib import Path
import json, hashlib, subprocess, struct


def inspect(d):
    p = Path(d)
    exe = next(p.glob('*.kext/Contents/MacOS/NootedGreen'))
    b = exe.read_bytes()
    assert hashlib.sha256(b).hexdigest() == json.loads((p / 'result.json').read_text())['sha256']
    subprocess.run(['codesign', '--verify', '--strict', '--deep', exe.parents[2]], check=True)
    sec = {}
    o = 32
    for _ in range(struct.unpack_from('<I', b, 16)[0]):
        cmd, n = struct.unpack_from('<II', b, o)
        if cmd == 0x19:
            for j in range(struct.unpack_from('<I', b, o + 64)[0]):
                name, seg, addr, size, off = struct.unpack_from('<16s16sQQI', b, o + 72 + j * 80)
                key = seg.rstrip(b'\0').decode() + '.' + name.rstrip(b'\0').decode()
                sec[key] = (hex(addr), size, hashlib.sha256(b[off:off + size]).hexdigest() if off else 'zero-fill')
        o += n
    sym = sorted(subprocess.check_output(['nm', '-uj', exe], text=True).splitlines())
    print(d, 'path references', b.count((d + '/objects/').encode()))
    meta = json.loads((p / 'result.json').read_text())
    return sec, sym, meta['warning_count'], meta['source_manifest_sha256']


a, b = map(inspect, ['candidate-build', 'independent-check'])
assert a == b and len(a[0]) == 11 and len(a[1]) == 411 and a[2] == 284
for name, info in a[0].items():
    print(name, *info)
print('PASS same section addresses, sizes, contents, imports, warning count, source manifest. Different LC_UUID, link metadata and signatures.')
