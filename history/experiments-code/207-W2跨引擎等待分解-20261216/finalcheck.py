from activity import *
from contextlib import redirect_stdout
import io
with redirect_stdout(io.StringIO()):
 import trial
assert len(trial.complete)==6 and len(trial.cb)==56
assert 'exit 0' in Path('trial/d.log').read_text()
ref=json.load(open('boot.json'))
for i in ['-before',*range(-1,18),'-after']:
 d=json.load(open('trial/d'+str(i)+'.json'))
 assert d['session']==ref['session'] and not d['issues'] and not d['w2'] and not d['rare']['faultCount']
 for k,v in ref['counters'].items():
  if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k:assert v==d['counters'][k]
print('guard PASS',d['time'])
by=collections.defaultdict(list)
for l in open('trial/d.txt'):
 i,m,enc,start,ret,rend,end,w,cs,ce,rs,re=map(int,l.split())
 assert w==0
 ev=events('slices/'+str(i)+'.bin')
 def pick(k):
  return [(s,t,h) for s,t,h in jobs(ev[k]) if start/1000<=s<t<=end/1000]
 c=pick(1);r=pick(0)
 assert c and all(h==855 for s,t,h in c)
 (s,t,h),=[v for v in r if v[2]==856]
 assert abs(s-re/1000)<=100
 if i<0:continue
 by[m].append([len(c),sum(y-x for x,y,z in c),t-s,sum(max(0,min(t,y)-max(s,x)) for x,y,z in c),c[-1][1]-t,sum(y-x for x,y,z in r if z!=856),sum(1 for x,y,z in r if z==7)])
for k,r in by.items():
 print('mode',k,'ccs pairs, CCS sum, RCS span, overlap, exit lead, unrelated RCS sum, context7 occurrences')
 print([round(median(v)) for v in zip(*r)],'all leads', [round(v[4]) for v in r],'all other RCS spans',[round(v[5]) for v in r])
print('timed and post max',max(int(l.split()[1]) for l in open('trial/d.log') if l.split()[0] in ('start','render','post')))
