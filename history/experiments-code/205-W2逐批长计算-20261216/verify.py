from retain import *
import json
ref=json.load(open('boot.json'))
for p in ['a-before','a-1','a0','a1','a2','a-after','incident/post','incident/final','incident/latest','incident/end']:
 d=json.load(open(p+'.json'))
 assert d['session']==ref['session'] and not d['issues'] and not d['rare']['faultCount'] and not d['w2']
 c=d['counters'];print(p,d['time'],*[c[k] for k in ['perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs','bcs5-count','bcs5-confirmed','gpu-reset-diag-count']])
 for k,v in ref['counters'].items():
  if k.startswith('csb-') or 'wait-timeout' in k:assert v==c[k],k
 if p in ['a2','a-after','incident/post','incident/final','incident/latest','incident/end']:
  target=json.load(open('a2.json'))['counters']
  assert all(c[k]==v for k,v in target.items() if k.startswith('bcs5-'))
for p in ['a1.bin','a2.bin','incident/bcs-wake-source-v1.bin']:
 b=Path(p).read_bytes()
 for offset in range(0,len(b),163872):
  n,f,h=scan(b[offset:offset+163872]);print(p,n,f,len(h));assert not f and not h
