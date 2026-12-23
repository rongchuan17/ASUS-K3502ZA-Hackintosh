"""Offline check of archived evidence and rejection tests. No GPU work."""
import copy,json,hashlib
from pathlib import Path
import health,observe,analyze
def read(p):return json.loads(Path(p).read_text())
def reject(f):
 try:f()
 except ValueError:return
 raise AssertionError('invalid fixture accepted')
assert __debug__
d=read('initial.json');assert health.inspect(d)==([],[])
for k in health.keys:
 u=copy.deepcopy(d);del u['counters'][k];assert health.inspect(u)[0]
for k in health.zero:
 u=copy.deepcopy(d);u['counters'][k]=1;assert health.inspect(u)[0]
for k in d['checks']:
 u=copy.deepcopy(d);del u['checks'][k];assert health.inspect(u)[0]
 u=copy.deepcopy(d);u['checks'][k]=False;assert health.inspect(u)[0]
for k in ['reports','unparsedReports','noise']:
 assert health.inspect(dict(d,**{k:1}))[0]
u=copy.deepcopy(d);u['counters']['bcs5-count']=1;assert health.inspect(u)[0]
u['counters']['bcs5-confirmed']=u['counters']['bcs5-stable']=1
assert not health.inspect(u)[0] and health.inspect(u)[1]
assert observe.delta(u,d) is None and observe.delta(d,dict(d,boot='different')) is None
reject(lambda:health.parse('"xe-wake-epoch" = 0 "xe-wake-epoch" = 1'))
for k in ['xe-q1-busyentry','xe-gt1-trace','xe-q8-rcs','asus-xe-q9-v1','asus-wait-map-v1','asus-ccs-timeout-v2','xe-slot3-foo']:
 assert health.parse('"'+k+'" = <0102>')[1]==[k]
print('Health schema, fault injection and boot boundaries OK')
rows=[analyze.Row(*map(float,l.split())) for l in Path('a1/frames').read_text().splitlines()][60:]
for key,val in [('state',5),('shown',0),('shown',rows[0].shown),('idx',3),('gs',0),('ge',-1)]:
 reject(lambda:analyze.measure([rows[0],rows[1]._replace(**{key:val})],120))
assert analyze.stats(range(1,101))==dict(n=100,median=50.5,p95=95,p99=99,maximum=100)
data=[analyze.analyze(Path(t)) for t in ['a1','b1','b2','a2']]
assert json.loads(json.dumps(data))==read('present.json')
assert [t['longCount'] for t in data]==[9,7,11,7]
assert all(v['interval']['n']==419 and not v['over25'] and not v['submits']['ccs'] and v['screen']==data[0]['screen'] and v['panel']==data[0]['panel'] and all(w['completeBeforePrevious']>0 for w in v['long']) for v in data)
assert not Path('c1/ok').exists()
excluded=read('c1-excluded.json')['data']
assert excluded['postMax']==90 and excluded['interval']['n']==419
for v in data+[dict(excluded,tag='c1')]:
 t=v['tag']
 lines=[l.split() for l in Path(t+'/power').read_text().splitlines()]
 print(t,'max active and post',*[max(int(l[3]) for l in lines if l[0]==key) for key in ('active','post')],'long',v['longCount'],'max gap',v['interval']['maximum'],'early',sum(z['completeBeforePrevious']>0 for z in v['long']))
latest=read('daily/20261217-031612-730081Z.json')
assert latest['delta']==observe.delta(d,latest) and health.inspect(latest)==([],[])
print('Presentation metrics, exclusions and saved deltas OK')
base=next(Path('..').glob('221-*'))
for l in (base/'SHA256SUMS').read_text().splitlines():
 sha,file=l.split(None,1)
 assert hashlib.sha256((base/file).read_bytes()).hexdigest()==sha,file
print('v25 signed-off file list unchanged')
