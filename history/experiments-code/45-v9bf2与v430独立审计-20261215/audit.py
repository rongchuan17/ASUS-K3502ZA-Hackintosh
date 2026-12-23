from pathlib import Path
import json, re, statistics as st, collections, subprocess as sp, shutil, tempfile, hashlib
def get(glob):return next(Path('..').glob(glob)).resolve()
w=get('44-*')
k=w/'候选/kernel-v9bf'
m=w/'候选/metal-v430'
def read(p):return json.loads(p.read_text())
def warnings(folder):
    return collections.Counter(re.sub(r'^.*?/([^/]+?):\d+:\d+: warning:',r'\1:',line) for r in read(folder/'log.json') for line in r['stderr'].splitlines() if ': warning: ' in line)
b=k/'candidate-build-v2'
a=warnings(get('43-*/候选/kernel-*/candidate-build'))
c=warnings(b)
print('warnings 43/44:',sum(a.values()),sum(c.values()),'added',sum((c-a).values()),'removed',sum((a-c).values()))
print(list((c-a).items())[:5])
manifest=read(b/'source-manifest-compiled.json')
print('source matches',sum(hashlib.sha256((k/'source'/n).read_bytes()).hexdigest()==sha for n,sha in manifest.items()),'of',len(manifest))
for prefix,base,delta,goal in [('26','26-*/候选/kernel-v9be2/source',k/'v9be2-to-v9bf2.diff',k/'source'),('43','43-*/候选/kernel-*/source',k/'v9be2-to-v9bf2.diff',k/'source'),('42','42-*/候选/metal-v428/source',m/'v428-to-v430.diff',m/'source')]:
    with tempfile.TemporaryDirectory() as td:
        d=shutil.copytree(get(base),Path(td)/'check')
        p=sp.run(['/usr/bin/patch','-p4','-t','-F','0','-i',str(delta)],cwd=d,capture_output=True,text=True)
        diff=sp.run(['diff','-qr',str(d),str(goal)],capture_output=True,text=True)
        print('patch on',prefix,'rc',p.returncode,'diff',diff.returncode,[x.name for x in d.glob('*.rej')],p.stderr[:100])
        if diff.returncode:print([x.split('/')[-1] for x in diff.stdout.splitlines()][:12])
cpu=read(w/'证据/metal-cpu-hook-microbench-v430.json')
for n,versions in cpu['summary_median'].items():
    for v,metrics in versions.items():
        data=[r for r in cpu['rows'] if r['version']==v and r['threads']==int(n)]
        assert len(data)==6
        for f,value in metrics.items():assert round(st.median(r[f[:-4]] for r in data),2)==value
print('CPU all medians matched',len(cpu['rows']))
ab=read(w/'证据/metal-ab-benchmark-v430.json')
trials=ab['trials']
print('GPU installed hook versions', [t['version'] for t in trials if t['version']+':' in t['stderr_hook']])
for item in ('temp_c','max_core_c'):
    print(item,[(t['pre_sensors'][item],t['post_sensors'][item]) for t in trials])
out=['mode,metric,v417,v428,v430,change_pct_417,change_pct_428,v430_trials']
for ix,mode in enumerate(ab['summary_median']['v4.17']):
    for f in ab['summary_median']['v4.17'][mode]:
        vals=[]
        for ver,metrics in ab['summary_median'].items():
            runs=[t for t in trials if t['version']==ver]
            data=[(t['rows'][ix][f] if mode!='power' else t['post_sensors']['max_core_c'] if f=='max_temp_c' else t[f[:-7]]) for t in runs]
            v=round((max if f=='max_temp_c' else st.median)(data),3)
            assert v==metrics[mode][f],(mode,f,v)
            vals.append(v)
        out.append(','.join(map(str,[mode,f,*vals,*[round(100*(vals[2]/old-1),2) for old in vals[:2]],'|'.join(map(str,data))])))
Path('gpu.csv').write_text('\n'.join(out)+'\n')
rows=list(map(json.loads,Path('live.jsonl').read_text().splitlines()))
print('live',len(rows),rows[0]['time'],rows[-1]['time'])
print('floor',collections.Counter(x['xe-gt-cur-floor-mhz'] for x in rows))
for f in rows[0]:
    if f!='time' and (rows[-1][f]!=rows[0][f] or f in ('xe-rec-resets','xe-stranded-null-timeouts','xe-wake-timeout-count','xe-rec-pend-resubmits','xe-stranded-wakes')):
        print(f,rows[0][f],rows[-1][f],rows[-1][f]-rows[0][f])
