import json,ast
from pathlib import Path
for n in ['c0','c1']:
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount'] and d['session']==json.load(open('after.json'))['session']
 for k,v in json.load(open('after.json'))['counters'].items():
  if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k:assert d['counters'][k]==v
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(x[6]==4 and 0<x[3]<=x[4]<=x[10] for x in frames)
 b=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(b)==168 and all(r[1]==2 and r[16]==0 and 0<r[13]<=r[14] for r in b)
 print(n,len(frames),len(b))
