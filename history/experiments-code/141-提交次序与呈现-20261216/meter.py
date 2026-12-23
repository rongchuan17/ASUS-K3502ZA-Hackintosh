from pathlib import Path
s=Path('probe.mm').read_text().replace('#include <atomic>','#include <atomic>\n#include <dlfcn.h>')
s=s.replace(' for(int i=0;i<19;i++)',''' using Stats=void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*);
 using Split=void(*)(uint64_t*,uint64_t*,uint64_t*);
 auto stats=(Stats)dlsym(RTLD_DEFAULT,"v9mtlinitfix_get_v49_stats");
 auto splitStats=(Split)dlsym(RTLD_DEFAULT,"v9mtlinitfix_get_stats");
 if(!stats||!splitStats)return 10;
 for(int i=0;i<13;i++)''').replace('18-i:i-1','12-i:i-1')
s=s.replace('int order[64];','''int order[64];
  uint64_t waits[33],timeouts[33],splits[33],drains[33];
  auto get=[&](int k){stats(nullptr,nullptr,nullptr,&waits[k],&timeouts[k]);splitStats(&drains[k],&splits[k],nullptr);};
  get(0);''').replace('[cb[j] commit];','[cb[j] commit];get(k+1);')
s=s.replace('  fflush(stdout);','''  for(int k=0;k<N;k++)fprintf(stderr,"wait %d %d %llu %llu %llu %llu\\n",i,k,waits[k+1]-waits[k],timeouts[k+1]-timeouts[k],splits[k+1]-splits[k],drains[k+1]-drains[k]);
  fflush(stdout);''')
Path('meter.mm').write_text(s)
Path('measure.py').write_text(Path('run.py').read_text().replace('./probe','./meter').replace('==608','==416'))
Path('summary.py').write_text(Path('analyze.py').read_text().replace('==608','==416').replace('range(1,19)','range(1,13)'))
