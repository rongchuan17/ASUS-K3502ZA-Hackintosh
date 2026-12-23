#include "wrapper.inc"
int main(int argc,char**argv){
 assert(argc==2);arg=atoi(argv[1]);
 std::mt19937 rand(1984);
 uint64_t live[]={0,5999999,6000000,6000001,20000000,250000000,250000001};
 tick=1000000000;
 unsigned diff=0;
 for(unsigned i=0;i<1000000;i++){
  tick+=rand()%470000000;
  auto e=rand()%6;auto l=live[rand()%7];
  for(int j=0;j<6;j++)trial::gXeEngBusyStartNs[j]=base::gXeEngBusyStartNs[j]=0;
  trial::gXeEngBusyStartNs[e]=base::gXeEngBusyStartNs[e]=l?tick-l:0;
  trial::gCs5SubmitN=base::gCs5SubmitN+=rand()%40;
  trial::gXeGtActiveNs=base::gXeGtActiveNs+=rand()%16000000;
  unsigned busy=i%23==0;
  trial::gXeGtPolicyBusy=base::gXeGtPolicyBusy=busy;
  uint32_t val=(i%2)?(rand()%110)<<23:((rand()%110)<<14)|1;
  base::wrapSetGTFrequencyMMIO(nullptr,val);
  trial::wrapSetGTFrequencyMMIO(nullptr,val);
  assert(base::gXeGtCurFloorMhz==trial::gXeGtCurFloorMhz&&base::gXeGtLastBusyPct==trial::gXeGtLastBusyPct);
  assert(base::gXeGtPolicyBusy==trial::gXeGtPolicyBusy&&base::gXeEngBusyStartNs[e]==trial::gXeEngBusyStartNs[e]);
  if(base::out!=trial::out){
   assert(arg<0&&!busy&&l>=6000000&&l<=250000000&&trial::out==(90u<<23));
   diff++;
  }
 }
 auto &g=trial::gt1;
 assert(diff==g.changed);
 if(arg<0)assert(diff&&g.drops>diff&&g.stale==0);
 else assert(!g.decisions&&!diff);
 printf("arg %d 1M decisions %llu heavy %llu drops %llu changed %u\n",arg,g.decisions,g.heavy,g.drops,diff);
 if(arg>=0)return 0;
 for(unsigned e=0;e<6;e++)for(auto start:{0ULL,tick-5999999ULL,tick-6000001ULL}){
  auto old=g.stale;
  assert(g.adjust({},1500,600,0,tick,6000000,e,[&](unsigned j){assert(j==e);return start;})==600&&g.stale==old+1);
 }
 uint64_t v[261];g.snapshot(v);assert(v[3]==18);
 auto f=fopen("sample.bin","wb");assert(f&&fwrite(v,sizeof v,1,f)==1);fclose(f);
}
