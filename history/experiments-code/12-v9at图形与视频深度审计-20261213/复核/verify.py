"""Offline integrity and measurement checks for the archived run only."""
from pathlib import Path
import subprocess as sp,sys,hashlib,json,csv,re
f=Path(__file__).resolve().parent
e=f.parent/'证据'
def text(name):return (e/name).read_text()
def output(name):return dict(x.split('=',1) for x in name.split() if '=' in x)
def table(name):return list(csv.DictReader(text(name+'.csv').splitlines()))
def subset(row,names,val='0'):return all(row[k]==val for k in names.split())
assert text('identity-before.txt')==text('identity-end.txt') and 'MISMATCH' not in text('identity-before.txt')
hashes=json.loads((f.parents[1]/'01-当前已验证基线/工具/gpu-files.json').read_text())
for line in text('encoders.txt').splitlines():
 h,p=line.split();assert hashes['V9AV1/'+Path(p).name]==h
ids=[(l.split()[1],l.split()[-1]) for l in text('code.txt').splitlines()]
assert ids[:2]==ids[2:]
for src,res in [('measure','rate'),('size','size'),('qp','qp')]:
 assert sp.check_output([sys.executable,'-B',f/(src+'.py')])==(e/(res+'.csv')).read_bytes()
result={};enc=[];score=[]
for file,count,frames in [('encode',22,75),('rate',10,240),('rate-simple',10,240),('rate-reverse',10,240),('qp0',5,240),('qp1',5,240),('qp2',5,240),('size',20,180)]:
 lines=text(file+'.txt').splitlines()
 sessions=[output(l) for l in lines if l.startswith('codec=')]
 assert len(sessions)==count
 for d in sessions:
  assert d['hw']=='1' and int(d['encoded'])==frames and d['sync']==d['intra'] and subset(d,'hrc prep reorder fps errors flush badPTS badDur badNAL headers disagree')
 if file!='encode':
  dec=[output(l) for l in lines if l.startswith('score ')]
  assert len(dec)==count and all(r['errors']=='0' and int(r['decoded'])==frames for r in dec)
  assert len([l for l in lines if l.startswith('f ')])==count*frames
  score.extend(dec)
 enc.extend(sessions)
 if file=='encode':
  for codec in ['h264','hevc']:
   a=[d for d in sessions if d['codec']==codec]
   assert [int(d['case']) for d in a]==list(range(11))
   assert a[1]['frames']=='0' and a[1]['sync']=='0,12,24,36,48,60,72,'
   assert a[2]['sec']=='0' and a[2]['sync']=='0,60,'
   assert subset(a[3],'sec frames') and a[3]['sync']=='0,45,'
   assert subset(a[4],'change frames') and a[4]['sync']=='0,45,'
   assert a[5]['sync']=='0,7,29,60,61,'
   assert all(d['advQ']=='1' and d['advSec']=='1' for d in a)
   assert all(a[i]['quality']=='0' and a[i]['hash']==a[0]['hash'] for i in [6,7,8])
 if file=='rate':original={(r['codec'],r['case']):r['hash'] for r in sessions}
 if file=='rate-reverse':assert original=={(r['codec'],r['case']):r['hash'] for r in sessions}
result['encoding']=dict(sessions=len(enc),frames=sum(int(d['encoded']) for d in enc),decoded=sum(int(d['decoded']) for d in score),decoder_property_status=sorted({d['property'] for d in score}))
for name in ['mipcheck','managed']:
 a=table(name);summary={}
 for gen in ['0','1']:
  rows=[r for r in a if r['gen']==gen];bad=[]
  for r in rows:
   wrong=int(r['bad_blit'])>0
   assert wrong==(int(r['bad_compute'])>0)==(gen=='1' and int(r['width'])<=4 and int(r['level'])>=2)
   if wrong:
    assert r['blit']==r['compute']=='17'
    bad.append(r)
  summary[gen]=dict(levels=len(rows),failed_levels=len(bad),textures=sum(r['level']=='0' for r in rows),failed_textures=len({tuple(r[k] for k in ('width','height','fmt','expected')) for r in bad}))
 result[name]=summary
for name in ['mip','resolve']:
 rows=table(name);result[name]=dict(rows=len(rows),pixels=sum(int(r['pixels']) for r in rows),bad_pixels=sum(int(r['bad']) for r in rows))
assert result['resolve']['rows']==96 and result['resolve']['bad_pixels']==0 and result['mip']['bad_pixels']==3
dispatch=table('dispatch');assert len(dispatch)==240 and all(subset(r,'bad_reductions bad_histogram extra_results bad_arguments') for r in dispatch)
result['dispatch']=dict(cases=len(dispatch),threads=sum(int(r['n'])*int(r['groups']) for r in dispatch))
p=text('planes.txt')
assert p.count('rc 0 ')==p.count('using_hw=yes')==p.count('bad=0,0 failed=0,0')==6
frames=[int(v) for v in re.findall(' frames=(\\d+)',p)]
assert frames==[60,30,60,30,30,15] and [(int(a),int(b)) for a,b in re.findall('mapped=(\\d+),(\\d+)',p)]==[(n,n) for n in frames]
result['video_import']=dict(frames=sum(frames),planes=2*sum(frames))
states=[json.loads(text(n+'.json')) for n in 'before after-encode after-rate after-qp after-graphics after-mip after-planes after-size end'.split()]
for s in states:
 assert s['boot'].split(',')[0]==states[0]['boot'].split(',')[0] and not s['reports_since_boot']
 assert s['gpu']['xe-gpu-reset-diag-count']==s['gpu']['xe-rec-resets']==s['gpu']['xe-fwack-timeouts']==0
 assert s['trace']['asus-ui-timeout-v1']['next']==s['gpu']['xe-bcs-synthetic-retire-blocked']==1
result['stability']=dict(times=[s['time'] for s in states],changed=[k for k in states[0]['gpu'] if len({s['gpu'][k] for s in states})>1])
print(json.dumps(result,indent=2))
