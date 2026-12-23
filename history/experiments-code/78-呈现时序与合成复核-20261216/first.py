from pathlib import Path
import re,struct
for p in sorted(Path('.').glob('2?C-dual.bin')):
 t=int(re.search('STAGE 301 (.+)',p.with_suffix('.log').read_text())[1])
 x=list(struct.iter_unpack('<9Q',p.read_bytes()[20:]))
 print(p,'render commit in/out, GPU start/end, compute commit in/out GPU start/end, complete')
 for a,b,c,d,gs,ge,cs,ce,done in x[::200]:print(*[round((v-t)*1e-6,2) for v in (a,b,gs,ge,c,d,cs,ce,done)])
