"""Local process pacing A/B. No change to system preferences or libraries."""
import subprocess as sp, os,time,sys,json,re,statistics as st
from pathlib import Path
z=Path(sys.argv[1])
ev=Path(__file__).resolve().parent.parent/'证据'
rows=[]
for i,pace in enumerate([0,1,1,0,0,1]):
    env=dict(os.environ)
    assert not any(k.startswith('V9MTL_MQ_PACE') for k in env)
    if not pace:env['V9MTL_MQ_PACE']='0'
    with (ev/'env.txt').open('a') as out:
        print(i,pace,time.strftime('%H:%M:%S'),file=out,flush=True)
        sp.run(['pmset','-g','therm'],stdout=out,stderr=out)
        for line in sp.check_output(['ps','-axo','pcpu,rss,comm'],text=True).splitlines():
            if line.endswith('/WindowServer'):print('WindowServer',line.split()[:2],file=out)
    start=time.monotonic()
    worker=sp.Popen([z/'suite','--worker','12'],env=env,text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
    try:
        main=sp.run([z/'pace'],env=env,text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=22)
        w=worker.communicate(timeout=18)[0]
    finally:
        if worker.poll() is None:worker.terminate();worker.wait()
    elapsed=time.monotonic()-start
    (ev/f'long{i}.csv').write_text(main.stdout+w)
    assert main.returncode==worker.returncode==0
    lines=main.stdout.splitlines()
    vals={k:float(v) for line in lines if line.startswith(('PART2','V49')) for k,v in re.findall(r'(\w+)=([.0-9]+)',line)}
    vals.update(pace=pace,worker=int(re.search('frames=(\\d+)',w)[1]),duration=round(elapsed,3))
    vals['over_pct']=round(100*vals['over16ms']/vals['fg_frames'],3)
    vals['sum']=vals['total_submits']+vals['worker']
    vals['wait_p99']=round(sorted(float(l.split(',')[5])-float(l.split(',')[4]) for l in lines if l.startswith('F,'))[int(.99*vals['fg_frames'])],3)
    vals["heavy"]=vals["worker"]+(vals["total_submits"]-vals["fg_frames"])/3
    print(i,vals,flush=True)
    rows.append(vals)
    time.sleep(3)
med={v:{k:st.median(r[k] for r in rows if r['pace']==v) for k in rows[0]} for v in (0,1)}
print(json.dumps(med,indent=2))
(ev/'long.json').write_text(json.dumps(dict(rows=rows,medians=med),indent=2))

fix=[]
for i,mode in enumerate([1,0,0,1,1,0]):
    env=dict(os.environ)
    if not mode:env['V9MTL_MQ_PACE']='0'
    line=sp.check_output([z/'fixed','350'],env=env,text=True,timeout=36)
    print(i,mode,line,flush=True)
    vals={k:float(v) for k,v in re.findall(r'(\w+)=([.0-9]+)',line)}
    assert vals['bg_draws']==7350 and vals['errors']==0
    vals.update(pace=mode,mixed_per_s=1000*(7350+vals['fg_frames'])/vals['elapsed_ms'],bg_per_s=7350000/vals['elapsed_ms'])
    fix.append(vals)
    time.sleep(1)
med={v:{k:st.median(r[k] for r in fix if r['pace']==v) for k in fix[0]} for v in (0,1)}
(ev/'fixed.json').write_text(json.dumps(dict(rows=fix,medians=med),indent=2))
