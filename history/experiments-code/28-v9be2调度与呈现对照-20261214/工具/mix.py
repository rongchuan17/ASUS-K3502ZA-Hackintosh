from base import *
from xepm import watts
lib=tool.parent/'候选/metal-v420/libv9mtlinitfix.dylib'
def env(arm):
 x={'V9MTL_INITFIX_LOG':'1'}
 if arm=='C':x.update(V9MTL_V420_FORCE='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(lib),DYLD_INSERT_LIBRARIES=str(lib))
 return x
def main():
 d=out/sys.argv[1];d.mkdir()
 check(sha(lib)=='08de196c3f2d79f941d224b24f9ec867633341c653087cf603267623472d9bc4','image')
 check(load(out/'v420-regression/v420_regression.json')['passed']==19,'functional')
 save(d/'before.json',verify(16))
 records=[]
 try:
  for n in [1,4,8]:
   for arm in sys.argv[2]:
    tag='%02d%s'%(len(records)+1,arm)
    for _ in range(30):
     a=rapl()
     if a['temp']<=89:break
     time.sleep(.8)
    else:raise RuntimeError('hot')
    count=int(sys.argv[3])//n
    p=sp.run([tool/'mixed',str(n),str(count)],env=v.dc.clean_env(env(arm)),capture_output=True,text=True,timeout=45)
    b=rapl()
    log=p.stdout+p.stderr;(d/(tag+'.log')).write_text(log)
    print(tag,log[:250],flush=True)
    check(p.returncode==0,('exit',p.returncode,log[-320:]))
    ver='v4.20' if arm=='C' else 'v4.17'
    check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[ver],'version')
    x=v._parse_kv_metrics(next(x for x in log.splitlines() if x.startswith('MIXED')))
    check(x['samples']==n*count and x['checked']==x['handoffs']==2*n*count and x['waits']>0 and not any(x[k] for k in ['errors','wrong','oom','tmo','active','pending']),'result')
    x.update(arm=arm,tag=tag,**watts(a,b),t0=a['temp'],t1=b['temp'])
    records.append(x)
    check(b['temp']<b['tj']-3,'heat')
    time.sleep(1)
   verify(16)
  table(d/'results.csv',records)
 finally:save(d/'after.json',verify(16))
if __name__=='__main__':main()
