from pathlib import Path
import json,hashlib,subprocess as sp
f=Path('候选/libxedrv.dylib')
assert hashlib.sha256(f.read_bytes()).hexdigest()=='e9556cffba272649e90fed4c46f806e4d452ec4e8a037ab5d70a4e7d95397598'
sp.run(['codesign','--verify','--strict',f],check=True)
assert len(Path('checked-test.log').read_text().splitlines())==2
ref=json.load(open('current.json'))
for n in 'b0 x0 x2 b2 x3 b3 b4 x4'.split():
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(rows)==20 and all(r[0]==i and 0<r[3]<=r[4] for i,r in enumerate(rows))
 image=Path(n+'.err').read_text().splitlines()[0]
 assert image=='image '+(str(f.resolve()) if n.startswith('x') else '/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 for part in ('before','after'):
  d=json.load(open(n+'-'+part+'.json'))
  assert d['session']==ref['session'] and not d['issues'] and not d['rare']['faultCount']
  assert all(d['counters'][k]==v for k,v in ref['counters'].items() if k.startswith(('bcs5-','csb-')) or 'wait-timeout' in k)
print('PASS 8 processes, 160 batches, 10240 fills, 16 snapshots, W1',ref['session'])
