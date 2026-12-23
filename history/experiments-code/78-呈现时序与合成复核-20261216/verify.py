from pathlib import Path
import json,re,math,struct,subprocess as sp,sys
for tool,result in [('check','checks'),('stats','results'),('correlation','observations'),('stage_stats','stages'),('kernel_stats','kt'),('first','first'),('early_stats','early_results')]:
 assert sp.check_output([sys.executable,'-B',tool+'.py'])==Path(result+'.log').read_bytes(),tool
names='0c 1m 2C 3M 4M 5C 6M 10C 11C 12C 13C 20C 21C 22C 23C 30C 31C 40C 41C 42C 43C'.split()
assert sorted(x.stem.split('-')[0] for x in Path('.').glob('*-after.json'))==sorted(names)
for n in names:
 c=json.loads(Path(n+'-after.json').read_text())['counters']
 assert not any(c[k] for k in 'bcs5-count wake-timeout-count gpu-reset-diag-count rec-resets csb-invalid-bank-guards rcs-q-no-progress'.split())
 if n=='6M':continue
 raw=[list(map(float,x.split()))for x in Path(n+'.txt').read_text().splitlines()]
 assert all(x[6]==4 and x[0]<=x[1]<=x[7]<=x[2]<=x[8] and x[2]<=x[3]<=x[4] for x in raw)
 if n in ('30C','31C'):
  z=list(struct.iter_unpack('<9Q',Path(n+'-dual.bin').read_bytes()[20:]))
  a=[list(map(int,l.split()[1:]))for l in Path(n+'-dual.log').read_text().splitlines() if l.startswith('KT ')]
  assert len(set(tuple(t[:2]) for t in a))==24
  for j,k,ar,br,ac,bc in a:
   t,u,v,w,r,h,s,e,d=z[200*j+k]
   if k==0:
    assert t<=ar<=br<=r<=h<=v<=ac<=bc<=s<=e<=d
    print(n,j,'render commit ms,return to kernel,kernel clock span, GPU',*[round(x/1e6,4) for x in (u-t,ar-u,br-ar,h-r)])
print('PASS')
