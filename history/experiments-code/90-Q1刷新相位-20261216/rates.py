from pathlib import Path
import struct, re,ast
for i in [81,84,85,86,89,90]:
 root=next(Path('..').glob(str(i)+'-*'))
 sec=[]
 for f in sorted(root.glob('?C-dual.bin')):
  raw=f.read_bytes()
  sz=struct.unpack_from('<5I',raw)[2]
  rows=list(struct.iter_unpack('<%dQ'%(sz//8),raw[20:]))
  assert len(rows)==1600
  sec.append((max(t[8] for t in rows)-int(re.search('STAGE 401 (.+)',f.with_suffix('.log').read_text())[1]))/1e9)
 n=near=0
 for l in Path('phase.log').read_text().splitlines():
  if not l.startswith(str(i)+' '):continue
  if int(l.split()[1])<3:continue
  x=ast.literal_eval(l[l.index('['):l.index(']')+1])
  n+=sum(x);near+=sum(x[:2]+x[6:])
 print(i,len(sec),round(len(sec)*1600/sum(sec)),near,n,round(100*near/n,1))
