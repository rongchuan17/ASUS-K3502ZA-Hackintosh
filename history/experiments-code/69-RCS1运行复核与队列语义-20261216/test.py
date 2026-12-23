from guard import *
base=numbers(next(root.glob('56-*/证据/pre')).read_text())
fault=numbers(next(root.glob('58-*/现场/counters')).read_text())
now=numbers(Path('now.txt').read_text())
assert not health(base,'rcs1')
assert fault['gpu-reset-diag-count']==0 and health(fault,'rcs1')
assert health(now,'rcs1') and now['wake-bcs-timeout-count']==1
assert health(base,'bcs5')
d=dict(base)
for k in 'count stable confirmed expired moved active pointer'.split():d['bcs5-'+k]=0
assert not health(d,'bcs5')
d['bcs5-count']=1
assert health(d,'bcs5')
d['bcs5-confirmed']=d['bcs5-stable']=1
assert not health(d,'bcs5')
assert health(d,'bcs5-rotate')
for k in keys:assert health({a:b for a,b in base.items() if a!=k},'rcs1')
assert reporttime('Kernel_2026-12-16-110911_local.gpuRestart')>dt.datetime(2026,12,16,11,8,6).timestamp()
print('normal, fault, now, missing counters, unresolved/confirmed, time passed')
for k in sorted(now.keys()&fault.keys()):
 if k.startswith(('rcs-q-','bg-service-','perf-rb-submits-','wake-timeout-count','wake-bcs-timeout-count')):print(k,now[k]-fault[k])
