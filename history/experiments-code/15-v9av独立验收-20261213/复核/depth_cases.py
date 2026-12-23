from pathlib import Path
import subprocess as sp,sys,json,re
z=Path(sys.argv[1])
cases=[
('D32-65','--size 65'),('D32-65-r2','--size 65'),('D32-65-r3','--size 65'),
('D32-256','--size 256'),('D16-65','--size 65 --d16'),('D32S8-65','--size 65 --d32s8'),
('D32-load','--size 257 --load-pass'),('D32S8-load','--size 65 --d32s8 --load-pass'),
('D32-parallel','--size 65 --parallel'),('D32-heap','--size 65 --heap'),('D16-heap','--size 65 --d16 --heap'),
('D32-noopt','--size 65 --no-opt'),('D32S8-split','--size 65 --d32s8 --split-stencil-clear'),
('D32-512','--size 512'),('D32-512-r2','--size 512')]
rows=[]
for name,flags in cases:
 p=sp.run([z/'depth',*flags.split()],timeout=18,text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
 print(name,p.returncode,p.stdout,flush=True)
 if p.returncode not in (0,1):break
 parts=dict(re.findall(r'(\w+)=([^\s]+)',p.stdout))
 rows.append(dict(name=name,flags=flags,rc=p.returncode,**parts))
(Path(__file__).resolve().parents[1]/'证据/depth.json').write_text(json.dumps(rows,indent=2))
