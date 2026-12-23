from map import *
import json,hashlib
b=Path('fixture.bin').read_bytes()
assert list(parse(b))==[(20751,20751,32,0,{32:(27,3331,3329)})]
p=16+2352*(4+(20751-5)%12)
for off in [0,2336,2344,1176+8+32*32,1176+8+32*32+28,1176+8+27*32+8]:
 c=bytearray(b);c[p+off]^=1
 assert not any(r[-1] for r in parse(c))
d=json.load(open('checked.log'))
f=next(Path('候选/w1/checked').glob('*.kext/Contents/MacOS/NootedGreen'))
assert hashlib.sha256(f.read_bytes()).hexdigest()==d['sha256'] and b'asus-wait-map-v1' in f.read_bytes()
assert d['source_manifest_unchanged'] and not d['installed']
print('fixture, six rejection cases and checked binary OK')
