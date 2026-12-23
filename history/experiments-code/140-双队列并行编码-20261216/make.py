from pathlib import Path
def read(p):return next(Path('..').glob('139-*/'+p)).read_text()
s=read('probe.mm').replace('#include <atomic>','#include <atomic>\n#include <dispatch/dispatch.h>')
s=s.replace('int main(){','int main(int argc,char **argv){')
a=s.index('  for(unsigned j=0;j<N;j++){\n   enc')
b=s.index('  uint64_t ts[65]',a)
s=s[:a]+'''  auto encode=[&](unsigned lo,unsigned hi)->int{
   @autoreleasepool {
'''+s[a:b].replace('j=0;j<N','j=lo;j<hi')+'''   }
   return 0;
  };
  int split=(N+1)/2;
  int result[2]={0,0};
  auto run=[&](size_t k){result[k]=k?encode(split,N):encode(0,split);};
  if(argc>1)dispatch_apply(2,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t k){run(k);});
  else {run(0);run(1);}
  if(result[0]||result[1])return 4;
'''+s[b:]
Path('probe.mm').write_text(s.replace('usleep(42000)','usleep(150000)'))
s=read('run.py')
i=s.index("sp.Popen(")
j=s.index(" as p:",i)
s=s[:i]+"""sp.Popen(['./probe']+(['parallel'] if n.startswith('p') else []),stdout=f,stderr=err,env=dict(os.environ,V9MTL_INITFIX_LOG='1'))"""+s[j:]
Path('run.py').write_text(s.replace('usleep(42000)','usleep(150000)'))
Path('compare.sh').write_text(read('compare.sh').replace('compare.py','run.py').replace('b*)','*)').replace(" x*) grep 'v4.38.*installed hooks' \"$name.err\";;",''))
