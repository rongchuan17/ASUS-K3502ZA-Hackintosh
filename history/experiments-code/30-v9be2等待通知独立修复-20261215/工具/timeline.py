"""Capture Metal timing properties after each batch has drained. No additional handlers."""
from context import *
from bench422 import trial
def prepare(n):
 s=(tool/('parallel%d.mm'%n)).read_text()
 def patch(a,b):
  nonlocal s
  check(s.count(a)==1,a);s=s.replace(a,b)
 patch('double start, returned, completed;','double start, returned, completed, gpuBegin, gpuFinish;')
 patch('''                        for (id<MTLCommandBuffer> cb : burstCBs) {''','''                        int readbackIndex=0;
                        for (id<MTLCommandBuffer> cb : burstCBs) {
                            Sample *entry=data+((size_t)i*burstsPerQueue+r)*burstDepth+readbackIndex++;
                            entry->gpuBegin=1000.0*cb.GPUStartTime;
                            entry->gpuFinish=1000.0*cb.GPUEndTime;''')
 patch('queue,idx,start,returned,completed','queue,idx,start,returned,completed,gpuBegin,gpuFinish')
 patch('%d,%d,%.6f,%.6f,%.6f','%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f')
 patch('m.start,m.returned,m.completed);','m.start,m.returned,m.completed,m.gpuBegin,m.gpuFinish);')
 path=scripts/('parallel%d.mm'%n)
 path.write_text(s)
 sp.run(['/usr/bin/clang++','-O2','-std=c++17','-fobjc-arc',path,'-framework','Foundation','-framework','Metal','-framework','IOKit','-o',path.with_suffix('')],check=True)
 sp.run([path.with_suffix(''),'--selftest-counters'],check=True)
def main():
 for n in [2,4]:prepare(n)
 trial.__globals__['tool']=scripts
 d=out/'timeline';d.mkdir()
 save(d/'before.json',verify(16))
 r=[]
 try:
  for n,depth in [(4,6),(2,4),(4,4)]:
   for arm in 'ACCA':
    tag='%02d%s'%(len(r)+1,arm)
    x=trial(d,tag,n,depth,arm)
    r.append(x)
    table(d/'results.csv',r)
    check(sum(0<t['gpuBegin']<=t['gpuFinish'] for t in rows(d/(tag+'.csv')))>=2800,'timestamps unavailable')
    time.sleep(1.7)
   verify(16)
 finally:save(d/'after.json',verify(16))
if __name__=='__main__':main()
