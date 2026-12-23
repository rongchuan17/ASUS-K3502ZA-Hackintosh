import statistics as st,sys,json
from pathlib import Path
def summarize(group):
 rows=[]; windows=[]
 for name in group:
  x=name.startswith('x')
  path=Path('trial/libxedrv.dylib').resolve() if x else Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
  err=Path(name+'.err').read_text().splitlines()
  assert [s for s in err if s.startswith(('image ','copy '))]==['image '+str(path),'copy '+str(path)]
  data=[list(map(int,l.split())) for l in Path(name+'.txt').read_text().splitlines()]
  assert len(data)==20
  peak=0
  for i,(t,n,z,enc,total,p,g,a,b,c) in enumerate(data):
   assert i==t and enc==b-a and total==c-a and a<b<c
   assert (n,z)==[(1,4096),(8,1024),(32,512),(32,4096),(8,16384)][i%5]
   cap=65664//(((z+126)//64)*64) if x else 1
   expected=2*((n+cap-1)//cap)
   peak=max(peak,expected*65664)
   assert (g,p)==(expected,peak),(name,i,g,p,expected,peak)
  rows.extend(data[1:])
  print(name,'copies',sum(2*r[1] for r in data),'gets',sum(r[6] for r in data),'peak',peak)
  if Path(name+'.panel').exists():
   frames=[list(map(float,l.split())) for l in Path(name+'.panel').read_text().splitlines()]
   assert all(r[6]==4 for r in frames)
   v=sorted(set(round(r[5]*1e6) for r in frames if r[5]>0))
   gaps=list(zip(v,v[1:]))
   print(name,'frames',len(frames),len(v),'period',st.median(b-a for a,b in gaps),'long',sum(b-a>12500 for a,b in gaps),'max',max(b-a for a,b in gaps))
   for r in data[1:]:
    start=r[7]/1000
    if v[0]<=start-33333 and start+80000<=v[-1]:
     windows.append([sum(start+l<=a+k*8333<start+h for a,b in gaps for k in range(1,round((b-a)/8333))) for l,h in [(-33333,0),(0,33333),(0,80000)]])
 if windows:print('windows',len(windows),'miss',list(map(sum,zip(*windows))))
 for i in range(5):
  s=[r for r in rows if r[0]%5==i]
  print(*s[0][1:3],len(s),*[round(st.median(r[j] for r in s)/1e6,3) for j in (3,4)],round(max(r[4] for r in s)/1e6,3))
for group in sys.argv[1:]:summarize(group.split(','))
