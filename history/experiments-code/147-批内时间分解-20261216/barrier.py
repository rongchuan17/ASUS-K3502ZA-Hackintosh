from pathlib import Path
s=Path('meter.mm').read_text().replace('#include <atomic>','#include <atomic>\n#include <thread>')
i=s.index('  auto launch=now();')
j=s.index('  stats(nullptr',i)
s=s[:i]+'''  auto launch=now();
  uint64_t release=launch;
  if(mode==3){
   auto gate=dispatch_semaphore_create(0);
   auto readySubmit=dispatch_semaphore_create(0);
   int worker=atoi(argv[1])?1:0;
   std::thread peer([&]{
    dispatch_semaphore_signal(readySubmit);
    dispatch_semaphore_wait(gate,DISPATCH_TIME_FOREVER);
    lane(worker);
   });
   dispatch_semaphore_wait(readySubmit,DISPATCH_TIME_FOREVER);
   release=now();
   dispatch_semaphore_signal(gate);
   lane(1-worker);
   peer.join();
  }else for(int k=0;k<N;k++)submit(mode==0?k:mode==1?(k+split)%N:k/2+(k%2)*split);
'''+s[j:]
s=s.replace('%llu\\n",i,mode,j','%llu %llu\\n",i,mode,j').replace('launch,w1-w0);','launch,w1-w0,release);')
Path('lanes.mm').write_text(s)
Path('lanes.py').write_text(Path('cool.py').read_text().replace("'./meter'","'./lanes'"))
Path('compare.py').write_text(Path('analyze.py').read_text().replace('len(r)==17','len(r)==18').replace('*phases[5:8]','*phases[5:8],(x[17]-x[15])/1e6,abs(b[16][6]-x[6])/1e6'))
