from pathlib import Path
s=Path("waves.mm").read_text()
s=s.replace('int main(','''static std::atomic<int> reached[2];
static dispatch_semaphore_t barrier[2];
static void stage(int which, int n) {
 if(++reached[which]==n){
  fprintf(stderr,"STAGE %d %llu\\n",200+which*100,ticks());
  usleep(250000);
  fprintf(stderr,"STAGE %d %llu\\n",201+which*100,ticks());
  for(int j=0;j<n;j++)dispatch_semaphore_signal(barrier[which]);
 }
 if(dispatch_semaphore_wait(barrier[which],dispatch_time(DISPATCH_TIME_NOW,3*NSEC_PER_SEC)))abort();
}
int main(''').replace('auto group=','for(int idx=0;idx<2;idx++)barrier[idx]=dispatch_semaphore_create(0);auto group=')
s=s[:s.index('    if(k==200)')]+s[s.index('    unsigned idx=k;'):]
a=s.index('    if(k==0)trace[j][1]=')
b=s.index('    if(k==0)trace[j][7]=')
c=s.index('    if(k==0)trace[j][8]=')
d=s.index('    if(k==0)trace[j][11]=')
render=s[a:b].replace('id<MTLCommandBuffer> a=', 'a=')
compute=s[c:d].replace('id<MTLCommandBuffer> b=', 'b=')
commit=s[b:c]
s=s[:a]+'''    id<MTLCommandBuffer> a=nil,b=nil;
    if(k==0){
#ifdef COMPUTE_FIRST
'''+compute+'''    stage(0,n);
'''+render+'''#else
'''+render+'''    stage(0,n);
'''+compute+'''#endif
    stage(1,n);
    }else{
'''+render+'''    }
'''+commit+'''    if(k!=0){
'''+compute+'''    }
'''+s[d:]
Path('stage.mm').write_text(s)
s=Path('observed.py').read_text().replace("exe='./waves'","exe='./first'+('R' if int(name[:-6])%4 in (0,3) else 'K')").replace("['8','400']","['8','200']")
# name is e.g. 20C-dual
Path('stage_run.py').write_text(s)
