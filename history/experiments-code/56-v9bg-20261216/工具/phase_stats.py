from pathlib import Path
import struct,statistics as st,math
for v in 'AB':
 all_rows=[]
 for p in sorted(Path('证据/phases').glob('?'+v+'frames.bin')):
  r=list(struct.iter_unpack('<6Q',p.with_name(p.name.replace('frames','eight')).read_bytes()))
  start=max(min(x[0] for x in r[j:j+180]) for j in range(0,len(r),180))
  end=min(max(x[3] for x in r[j:j+180]) for j in range(0,len(r),180))
  a=list(struct.iter_unpack('<6Q',p.read_bytes()[421*8:]))
  assert len(a)==210
  matched=[((d-a),(b-a),(c-b),(d-c),(e-c),(f-e),(d-f)) for a,b,c,d,e,f in a if start<=a and d<=end]
  print(p.name,len(matched),'longest',*[round(v/1e6,3) for v in max(matched)])
  all_rows+=matched
 if not all_rows:continue
 print(v,'work encode commit wait GPUstart-minus-return GPUspan return-minus-GPUend')
 for t in (0,50000000,100000000):
  rows=[r for r in all_rows if r[0]>t]
  if rows:print('above',t//1000000,'n',len(rows),'means',*[round(st.mean(c)/1e6,3) for c in zip(*rows)])
 print('invalid timestamp ordering',sum(r[5]<0 or r[6]<0 or r[4]+r[2]<0 for r in all_rows))
