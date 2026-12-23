#include <time.h>
#include <algorithm>
#include <vector>
static volatile uint64_t sink;
template<bool alt>static double timepass(unsigned n,int mode,int count){
 u={n==64?~0ULL:(1ULL<<n)-1,0,0,0,false,false,true,1,0};
 if(mode==1)u.target=1;
 if(mode==2)u.add=~u.mask;
 if(mode==3){u.add=1ULL<<63;u.target=u.add;}
 if(mode==4){u.add=1ULL<<63;u.target=u.add;im.ctx[63][0x78]=0;}
 auto trial=run(alt);
 auto start=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
 unsigned total=0,selected=0;
 for(int i=0;i<count;i++){
  auto sample=run(alt);total+=sample.n;selected+=!!sample.selected;
 }
 auto end=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
 assert(total==trial.n*unsigned(count)&&selected==!!trial.selected*unsigned(count));
 printf("%u,%d,%d,%d,%.5f\n",n,mode,trial.n,!!trial.selected,double(end-start)/count);
 sink=total+selected;im.ctx[63][0x78]=1;
 return double(end-start);
}
int main(){
 im.init();for(int i=0;i<64;i++)im.ctx[i][0x78]=1;
 puts("block,pos,variant,bound,mode,calls,filled,ns");
 std::mt19937_64 gen(3917);
 for(int j=0;j<12;j++){
  int seq[18];for(int i=0;i<18;i++)seq[i]=i;
  std::shuffle(seq,seq+18,gen);
  for(int key:seq){
   unsigned n=key<15?(2u<<(key/5)):(key==15?16:key==16?32:64);
   int mode=key<15?key%5:0;
   int count=(mode==2||n>8)?256:8192;
   for(int k=0;k<4;k++){
    bool b=((key+j)%2)^(k==1||k==2);
    printf("%d,%d,%d,",j,k,b);
    if(b)timepass<true>(n,mode,count);else timepass<false>(n,mode,count);
   }
  }
 }
}
