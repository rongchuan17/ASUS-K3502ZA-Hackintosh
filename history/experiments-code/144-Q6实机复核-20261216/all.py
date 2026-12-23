from pathlib import Path
import subprocess as s,sys
names=sorted(p.stem for p in Path('.').glob('*.json'))
for f in ['review','correlate']:
 with open(f+'.log','w') as out:s.run([sys.executable,f+'.py',*names],stdout=out,check=True)
