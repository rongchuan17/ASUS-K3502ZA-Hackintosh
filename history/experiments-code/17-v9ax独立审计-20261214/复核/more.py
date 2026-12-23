from live import *
def extra():
 check('verify-extra')
 for name,cmd,opts in [('res',[t/'res_r15_check'],{'REPEATS':'5'}),('one',[f/'big'],{}),('all',[f/'big'],{'ALL_UNSYNC':'1'}),('p202',[t/'test_p202_resource_sync'],{})]:
  j=job(name,cmd,opts);print(j,flush=True)
  assert j['rc']==0
 check('verify-large')
 gen=[]
 for k,order in enumerate([(0,1),(1,0),(1,0),(0,1),(0,1),(1,0)]):
  r={p:n.run_gen_round(bool(p)) for p in order}
  gen.append(dict(off=r[0],on=r[1],order=list(order)))
  print(k,r[0]['p99_ms'],r[1]['p99_ms'],r[1]['mq_timeouts'],flush=True)
  dump('gen',gen)
 check('verify-gen')
 u=n.V9AU_TESTS
 def loop_av():
  runs=[];s=time.monotonic()
  while time.monotonic()-s<9:
   x=job('loop-av'+str(len(runs)),[u/'video',n.SAMPLES/'av1-4k-10bit.mp4','hardware'],{'METAL_FIRST':'1'})
   runs.append(x)
  return runs
 with cf.ThreadPoolExecutor(3) as pool:
  m=pool.submit(job,'loop-mtl',[u/'suite','--worker','10'])
  v=pool.submit(job,'loop-vt',[u/'vt_v2_v3_verify',n.NATIVE_H264,n.NATIVE_HEVC])
  a=pool.submit(loop_av)
  m,v,a=m.result(),v.result(),a.result()
 secs=sum(common([m,v,z]) for z in a)
 dump('loop',dict(mtl=m,vt=v,av=a,overlap_s=secs))
 print('3-way aggregate',secs,len(a))
 assert all(z['rc']==0 for z in [m,v]+a)
if __name__=='__main__':
 for _ in range(200):
  if (e/'verify-out.json').exists():break
  time.sleep(4)
 else:raise RuntimeError('main suite pending')
 try:extra()
 finally:check('verify-last')
