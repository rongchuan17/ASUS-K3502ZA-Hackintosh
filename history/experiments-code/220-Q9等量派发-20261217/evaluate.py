from pathlib import Path
from statistics import median
from collections import Counter,defaultdict
import sys,q9,activity,struct,audit
out=Path(sys.argv[1])
modes=[1,4,4,1,4,1,1,4,1,4,4,1]
def blobs(s):
 b=Path(s+'.q9').read_bytes();assert len(b)==524352
 return b[:262176],b[262176:]
def load(i):
 stem=str(out/f'b{i}')
 a,b=blobs(stem+'a'),blobs(stem+'b')
 e=q9.merge([a,b])
 lo=q9.header(a[1])[0];hi=q9.header(b[0])[0]
 assert e[0].seq<=lo<hi<=e[-1].seq
 path=Path(stem+'b.csb')
 h,j=[struct.unpack_from('<I',Path(stem+s+'.csb').read_bytes(),12)[0] for s in 'ab']
 assert 0<j-h<4096
 r=activity.records(path)
 assert min(r)<=h and max(r)==j and not any(v[1] in (5080,5081,5082,5083) for v in r.values() if v[0]>h)
 return [v for v in e if lo<v.seq<=hi],activity.events(path)
prev=audit.check(out/'before.json')
pairs=defaultdict(dict);filtered=defaultdict(dict)
lanes=defaultdict(Counter)
meta={}
for line in open(out/'metal'):
 v=line.split()
 if v[0] in ('renderLaunch','second'):meta[int(v[1]),v[0]]=int(v[2])
rows=[]
for idx,line in enumerate(open(out/'times')):
 i,n,enc,start,ret,rend,end,wait,cs,ce,rs,re=map(int,line.split())
 assert i==idx-1 and n==(1 if i<0 else modes[i])
 assert not wait and enc<=start<=meta[i,'renderLaunch']<=meta[i,'second']<=ret<=rend<=end and end-start<=50000000
 assert start<=cs<=ce<=end and start<=rs<=re<=rend
 if not (out/f'b{i}.json').exists():print('incomplete postcheck',i);continue
 d=audit.check(out/f'b{i}.json')
 delta=d['counters']['perf-rb-submits-ccs']-prev['counters']['perf-rb-submits-ccs'];prev=d
 q,ev=load(i)
 job=[list(activity.jobs(ev[k])) for k in range(3)]
 selected=[]
 for k in [0,1]:
  submissions=[s for s in q if s.engine==k and s.kind==3 and start<=s.begin<s.end<=end]
  group=[]
  for s in submissions:
   p=[p for p in q if p.engine==k and p.kind==4 and s.begin<=p.begin<=p.end<=s.end and p.seq<s.seq]
   if len(p)!=1:continue
   c=p[0].arg
   for x,y,z in job[k]:
    if z==c and start<=x*1e3<y*1e3<=end and p[0].begin<=x*1e3+1000:
     group.append((s.ch,c,x,y))
     lanes[k][s.ch,c]+=1
  selected.append(group)
 waits=[(v.engine,v.ch,v.arg) for v in q if v.kind==1 and start<=v.begin<=end]
 rows.append((i,n,enc,start,ret,rend,end,delta,job,selected,waits))
if (out/'after.json').exists():audit.check(out/'after.json')
print('contexts',lanes)
if not rows:sys.exit(0)
# Use only uniquely recurring contexts present in every timed interval.
chosen=[]
for k in [0,1]:
 common=set.intersection(*(set(j[:2] for j in s[k]) for *_,s,w in rows))
 print('common',k,common)
 chosen.append(common)
for i,n,enc,start,ret,rend,end,delta,job,selected,waits in rows:
 times=[(t-enc)/1000 for t in (start,rend,end)]+[(t-start)/1000 for t in (rend,end)]
 print('batch',i,'parts',n,'encode render all from commit R/all',*[round(t) for t in times],'ccs',delta,'polls',Counter(waits))
 if i>=0:pairs[i//2][n]=times
 hits=[[v for v in selected[k] if v[:2] in chosen[k]] for k in (0,1)]
 if any(len(v)!=1 for v in hits):print('ambiguous',selected);continue
 (rch,rct,x,y),(cch,cct,s,t)=hits[0][0],hits[1][0]
 def other(k,ct):
  return sum(max(0,min(end/1000,b)-max(enc/1000,a)) for a,b,c in job[k] if c!=ct)
 ro,co=other(0,rct),other(1,cct)
 dep=[w for w in waits if w[:2] in [(0,rch),(1,cch)]]
 print('R/C csb from commit,exit diff,others R/C/B',*[round(v-start/1000) for v in [x,y,s,t]],round(y-t),*[round(v) for v in [ro,co,other(2,-1)]],'waits',dep)
 if i>=0 and ro<=200 and not co and delta==1 and not dep:filtered[i//2][n]=times
for label,g in [('all',pairs),('filtered',filtered)]:
 full=[r for r in g.values() if set(r)=={1,4}]
 print(label,'pairs',len(full))
 if not full:continue
 for m in (1,4):print(m,'median us',*[round(median(v)) for v in zip(*(r[m] for r in full))])
 for k in range(1,5):
  diff=[r[4][k]-r[1][k] for r in full]
  print('4-1',k,'diff',list(map(round,diff)),'median',round(median(diff)),'faster',sum(t<0 for t in diff))
