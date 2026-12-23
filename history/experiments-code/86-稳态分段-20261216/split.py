import struct,re,statistics
from pathlib import Path
from collections import defaultdict
totals=defaultdict(list)
for folder in (81,84,85):
 root=next(Path('..').glob(str(folder)+'-*'))
 for p in sorted(root.glob('[4567]C-dual.bin')):
  l=p.with_suffix('.log').read_text()
  start=int(re.search('STAGE 401 (.+)',l)[1])
  data=list(struct.iter_unpack('<9Q',p.read_bytes()[20:]))
  assert len(data)==1600
  end=max(x[-1] for x in data)
  def parts():
   for j in range(8):
    last=start
    for a,b,c,d,gs,ge,cs,ce,done in data[200*j:200*(j+1)]:
     assert last<=a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done
     yield [a-last,b-a,c-b,d-c,done-d,gs-a,ge-gs,cs-ge,ce-cs,done-ce, max(0,d-max(c,ge)), max(0,cs-max(d,ge))]
     last=done
    yield [end-last]+[0]*11
  row=[(end-start)/1e6]+[sum(x)/8e6 for x in zip(*parts())]
  assert abs(sum(row[1:6])-row[0])<1e-6
  totals[folder].append(row)
  print(folder,p.name[:2],*[round(x,1) for x in row])
for ids in [(81,),(84,85)]:
 print(ids,*[round(statistics.mean(x),2) for x in zip(*(v for i in ids for v in totals[i]))])
