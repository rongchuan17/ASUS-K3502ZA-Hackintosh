from pathlib import Path
import hashlib
f=Path(__file__).resolve().parent;root=f.parents[1]
for path in [next(root.glob(f'{n:02d}-*')) for n in [1,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24]]+[next((root/'07-增量诊断').glob('20261213-v9a'+v+'-*')) for v in 'uvw']+[next((root/'07-增量诊断').glob('20261214-v9a'+v+'-*重载*' if v=='z' else '20261214-v9a'+v+'-*')) for v in 'xyz']+sorted((root/'07-增量诊断').glob('20261214-v9b[abcd]-*')):
 if not (path/"SHA256SUMS.txt").is_file():continue
 for lst in ['SHA256SUMS.txt']+(['全量SHA256SUMS.txt'] if path.name.startswith('01') else [])+list(q.name for q in path.glob("POST_DEPLOY_SHA256SUMS.txt")):
  ok=0;bad=[]
  with (path/lst).open() as fp:
   for ln in fp:
    if not ln.strip():continue
    h,n=ln.rstrip('\n').split(maxsplit=1)
    p=path/n.lstrip('*')
    x=hashlib.sha256()
    try:
     with p.open('rb') as fh:
      for s in iter(lambda:fh.read(1024*1024),b''):x.update(s)
     if x.hexdigest()==h:ok+=1
     else:bad.append((n,h,x.hexdigest()))
    except OSError as err:bad.append((n,str(err)))
  print(path.name,lst,ok,len(bad),bad[:2],flush=True)
