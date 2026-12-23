"""Offline review of this capture only. Prints measured results, not a release pass."""
import csv, json, pathlib, re, collections
base=pathlib.Path(__file__).resolve().parents[1]
e=base/'证据'
def read(n):return (e/n).read_text()
def obj(n):return json.loads(read(n+'.json'))
def rows(n):
 with (e/(n+'.csv')).open() as f:return [dict((k,int(v)) for k,v in r.items()) for r in csv.DictReader(f)]
out={}
assert len(read('candidate.txt').splitlines())==94 and all(l.endswith(': OK') for l in read('candidate.txt').splitlines())
assert read('identity-final.txt')==read('end-identity.txt') and 'MISMATCH' not in read('end-identity.txt')
z=obj('depth')
assert len(z)==15 and all(r['rc']==1 and r['installed']=='0' and r['guard_failed']=='1' and r['result']=='FAIL' and all(float(r[k])==0 for k in ('sample','read','compute','blit')) for r in z)
assert all(r['BGR']==('(0,0,255)' if r['load']=='1' else '(0,255,0)') for r in z)
ctl=read('controls.txt').splitlines()
assert sum('depth_good=0 color_good=16384 total=16384' in l for l in ctl)==6
out['depth']=dict(failed=len(z),control_depth_matches=0,control_color_matches=98304,stencil={r['name']:[r['stencil'],r['expected']] for r in z if 'D32S8' in r['name']})
out['edges']={}
for name in ['edges','reverse','draw','prefill','red','black']:
 rr=rows(name)
 assert len(rr)==198 and all(r['blit_bad']==r['compute_bad'] for r in rr)
 if name in ('reverse','prefill','red'):assert all(all(r[k]==v for k,v in orig.items()) for r,orig in zip(rr,rows('edges')))
 out['edges'][name]=dict(cases=len(rr),bad_by_storage=[sum(r['io']==io and r['blit_bad']>0 for r in rr) for io in [0,1]],bad_pixels=sum(r['blit_bad'] for r in rr),total=sum(r['w']*r['h'] for r in rr),previous_color=sum(r.get('still_black',r.get('still_white',0)) for r in rr) if name in ('prefill','red','black') else None)
out['bad_dimensions_private']=[[r['w'],r['h']] for r in rows('edges') if r['blit_bad'] and not r['io']]
v=obj('video')
assert len(v)==7 and all(r['hardware'] and r['equal'] and r['rc']==0 and r['unique_pts']==r['frames']==r['reference']==r['matches'] for r in v)
out['video']=dict(samples=len(set(r['name'] for r in v)),warm=sum(r['frames'] for r in v if r['warm']),cold=sum(r['frames'] for r in v if not r['warm']))
assert re.findall(r'av1=(\d)',read('avonly.txt'))==list('0111'*3)
out['av1']=dict(cold_false=3,immediate_true=3)
surfaces=[dict(re.findall(r'(\w+)=(\S+)',s)) for s in read('surfaces.txt').splitlines() if s.startswith('fmt=')]
assert len(surfaces)==36 and surfaces[:12]==surfaces[12:24]==surfaces[24:]
assert sum(r['good']!=r['total'] for r in surfaces)==3 and read('surfaces.txt').endswith('bad_cases=3\n')
out['tracking']=surfaces[:12]
w=obj('wake-detail')
ui,=w['ui']
last=w['asus-bcs-recent-batch-v1']['tail'][-1]
assert last['stamp']==ui['before']['submitted']==ui['after']['returned']==216476 and last['index']==ui['index']==32
out['wake']=dict(batch_to_handler_ms=(ui['before']['time_ns']-last['ns'])/1e6,handler_ms=(ui['after']['time_ns']-ui['before']['time_ns'])/1e6)
pre=json.loads((base.parent/'10-v9at重启后独立验收-20261213/证据/after-final.json').read_text())
series=[obj(n) for n in 'before after-depth1 after-depth after-video after-control after-surfaces final after-black end'.split()]
assert all(s['boot'].split(',')[0]==pre['boot'].split(',')[0] and not s['reports_since_boot'] and s['trace']['asus-ui-timeout-v1']['next']==1 and s['gpu']['xe-gpu-reset-diag-count']==0 and s['gpu']['xe-rec-resets']==0 for s in series)
out['counter_samples']=[s['time'] for s in series]
out['previous_before_end']={k:[s['gpu'][k] for s in (pre,series[0],series[-1])] for k in ['xe-fwack-req-max-wait-us','xe-fwack-fallbacks','xe-plane-timeout-deferred','xe-bcs-synthetic-retire-blocked','xe-csb-pointer-hws-skips','xe-gpu-reset-diag-count','xe-fwack-timeouts']}
print(json.dumps(out,indent=2))
