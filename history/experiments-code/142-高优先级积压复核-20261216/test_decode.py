import struct,decode5,decode6,collections
from pathlib import Path
b=Path('detail.bin').read_bytes()
q=decode5.decode(b[:2051*8]);raw=b[2051*8:]
r=decode6.match(raw,q)
assert len(r['rows'])==2048 and not r['excluded']
assert all(x[-1]==42 for x in r['rows'][:-1]) and r['rows'][-1][-1] is None
names='unmarked waiting throttled no_credit_unprobed no_channel empty skipped no_el attempt attempt'.split()
for x in r['rows']:assert x[4]==names[x[0]%10]
print(collections.Counter(x[4] for x in r['rows']))
v=list(struct.unpack('<2050Q',raw))
def check():return decode6.match(struct.pack('<2050Q',*v),q)
v[1]^=1<<32
assert check()['excluded']==1
v[2]^=2048
assert check()['excluded']==2
v[-1]+=10
assert check()['excluded']==10
v[0]-=1
try:check()
except ValueError:pass
else:raise AssertionError
print('PASS stale, invalid, overwritten, snapshot sequence mismatch, saturation')
