import hashlib,json
from pathlib import Path
w=Path(__file__).resolve().parents[1]
for n in [46,52]:
 d=next(w.parent.glob(str(n)+'-*/候选/kernel*'))
 h=json.loads((d/'candidate-build/source-manifest-after.json').read_text())
 assert h=={str(p.relative_to(d/'source')):hashlib.sha256(p.read_bytes()).hexdigest() for p in (d/'source').rglob('*') if p.is_file()}
 print(n,len(h),'sources match build',h['ASUSCsbSemWaitFix.hpp'])
log=(w/'证据/tests.log').read_text().splitlines()
assert len(log)==72 and not any('failed' in r for r in log)
assert log[1:18]==log[19:36] and log[37:54]==log[55:]
assert len((w/'证据/reasons.log').read_text().splitlines())==2
assert len(json.loads((w/'证据/reasons.json').read_text()))==120
print('two builds, optimized / ASan + UBSan output consistent')
