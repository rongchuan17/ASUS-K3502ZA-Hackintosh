from pathlib import Path
import csv,json,statistics as st,math
e=Path(__file__).resolve().parents[1]/'证据'
def load(n):return json.loads((e/(n+'.json')).read_text())
for files,fields in [('edges draw triangle prefill red black','blit_bad compute_bad'),('mipcheck managed','bad_blit bad_compute'),('graphics resolve','bad bad_alpha'),('dispatch','bad_reductions bad_histogram extra_results bad_arguments')]:
 for name in files.split():
  rows=list(csv.DictReader((e/(name+'.txt')).read_text().splitlines()))
  print(name,len(rows),[sum(int(row[k]) for row in rows) for k in fields.split()])
print('depth',[(row['name'],row['good'],row['pixels'],row['stencil']) for row in load('depth') if row['good']!=row['pixels'] or 'd32s8' in row['flags']])
print('depth pixels',sum(int(row['pixels']) for row in load('depth')))
import re
res=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',l)} for l in (e/'res.txt').read_text().splitlines() if l.startswith('window ')]
for i in range(5):
 a=[r for r in res if r['round']==i]
 print(i,len(a),'under16',sum(r['drains']<16 for r in a),'zero',sum(r['drains']==0 for r in a), {k:sum(r[k] for r in a) for k in 'drains throttle dep_throttle failed skips px'.split()})
print('conserved',sum(r['drains']+r['throttle']==32 for r in res))
for p in sorted(e.glob("fresh-*.csv")):
 a=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(x for x in p.read_text().splitlines() if not x.startswith("#"))]
 b=[r for r in a if a[0]['tick']+.5<=r['tick']<=a[-1]['tick']-.1 and r['submit']>0 and r['shown']>0]
 q=[1000*(j['shown']-i['shown']) for i,j in zip(b,b[1:])]
 print(p.stem,len(b),'legacy',round(sum(round(v*.12)==2 for v in q)/len(q)*100,2), 'p99',round(sorted(q)[math.ceil(.99*len(q))-1],3),'lag50',round(st.median([(r['shown']-r['tick'])*1000 for r in b]),3))
for name in ['rate1080_v3','rate1080']:
 seg=[]
 for line in (e/(name+'.txt')).read_text().splitlines():
  if line.startswith('segment'):
   n,k,v=line.split()
   assert int(k)==len(seg)
   seg.append(int(v))
   if len(seg)==60:
    print(name,'avg/steady/max/min/above2300',*[round(v*.008,2) for v in (st.mean(seg),st.mean(seg[10:]),max(seg),min(seg))],sum(v*.008>2300 for v in seg))
    seg=[]
copy=[l for l in (e/'copy.txt').read_text().splitlines() if l.startswith('C,')]
print('copy',len(copy),sum(int(l.split(',')[-1]) for l in copy))
for p in sorted(e.glob('*pace-*.txt')):
 a=[[float(v) for v in l.split(',')[2:]] for l in p.read_text().splitlines() if l.startswith('F,')]
 s=sorted(a,key=lambda r:r[5]-r[0])[int(len(a)*.99)]
 print(p.stem,len(a),'p99sample',*[round(x,3) for x in [s[5]-s[0]]+[s[i+1]-s[i] for i in range(5)]])
