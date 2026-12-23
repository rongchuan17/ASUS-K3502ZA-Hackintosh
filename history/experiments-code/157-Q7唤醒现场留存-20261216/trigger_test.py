import watch,tempfile,pathlib,incident
original=watch.fetch
calls=0
def simulate(i):
 global calls
 if i==1:return original(i)
 calls+=1
 b=bytearray(original(0))
 if calls>1:b[12:16]=(watch.epoch(b)+1).to_bytes(4,'little')
 return bytes(b)
watch.fetch=simulate
with tempfile.TemporaryDirectory(dir='.') as tmp:
 p=pathlib.Path(tmp)/'simulation'
 watch.capture(p,1)
 files=sorted(p.glob('*.bin'))
 rows,gaps=incident.merge(files)
 print('simulated trigger only',len(files),len(rows),len(gaps))
 assert len(files)>40 and rows
