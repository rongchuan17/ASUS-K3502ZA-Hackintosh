#include <cstdint>
#include <cstdio>
#include <cassert>
#include <thread>
#include <atomic>
#include <cstring>
uint32_t gDpSubmitN,gDpIsCompTrue,gDpSignalN,gDpIsCompN,gDispStampN,gS5PushN,gCsSamplePeriod;
bool gAsusBcsReady;
alignas(8) uint8_t ctx[256];
int obj,signals,stamps,bcs;
uint64_t val,clockNs=((1ULL<<36)-500000)*1000;
uint64_t mach_absolute_time(){return clockNs+=3000;}
struct Sample{template<class F>void observe(unsigned,F f){f();}}gDisplaySample;
namespace ASUSCsStateSamples{void readDisplay(const uint8_t*){}}
void xeEv(unsigned,unsigned,unsigned,unsigned){}
void asusBcsSubmitEvent(unsigned event,unsigned id,unsigned a,unsigned b){
 assert(event==88+bcs%2 && id==42 && a==7 && b==(event==88?9:(val&255)));bcs++;
}
#define FunctionCast(a,b) b
uint64_t gOrgDpSubmit(void*a,void*b){assert(a==&obj&&b==ctx);return val;}
bool gOrgDpIsComplete(void*a,void*b){assert(a==&obj&&b==ctx);return val&1;}
void gOrgDpSignal(void*a,void*b){assert(a==&obj&&b==ctx);signals++;}
void gOrgDispStamp(void*a,int i,uint32_t v){assert(a==&obj&&i==3&&v==uint32_t(val));stamps++;}
uint64_t gOrgS5Push(void*a,void*b,uint32_t c,uint32_t d,bool e,bool f){
 assert(a==&obj&&(b==ctx||!b)&&c==7&&d==9&&e&&!f);return val;
}
#include "wrappers.inc"
template<unsigned N> void save(AsusQ7::Trace<N>& t,const char*p){
 uint64_t a[N+3];t.snapshot(a);a[N+2]=clockNs;
 FILE*f=fopen(p,"wb");assert(f&&fwrite(a,sizeof(a),1,f)==1);fclose(f);
}
int main(){
 uint32_t id=42;memcpy(ctx+0x7c,&id,4);
 for(unsigned i=0;i<65536;i++){
  val=0xf000001000000000ULL+i;
  assert(xeDpSubmit(&obj,ctx)==val);
  assert(xeDpIsComplete(&obj,ctx)==bool(i&1));
  xeDpSignal(&obj,ctx);xeDispStamp(&obj,3,uint32_t(val));
  gAsusBcsReady=i%16<8;ctx[0x6c]=i%8;
  assert(xeS5Push(&obj,ctx,7,9,true,false)==val);
  assert(xeS5Push(&obj,nullptr,7,9,true,false)==val);
 }
 assert(stamps==65536&&signals==65536&&bcs==8192&&q7Push.count==4096&&q7Display.count==262144);
 save(q7Push,"push.bin");save(q7Display,"display.bin");
 AsusQ7::Trace<256> ring={};
 ring.record(AsusQ7::Push,0,1);ring.record(AsusQ7::Push,2,1);assert(!ring.count);
 std::thread th[4];std::atomic<int> done{0};
 for(int i=0;i<4;i++)th[i]=std::thread([&,i]{
  for(uint64_t j=1;j<=100000;j++){
   uint64_t a=j*4+i;
   ring.record(AsusQ7::Push,a*1000,(a+a%32768)*1000);
  }done++;
 });
 int checks=0;
 do{
  uint64_t v[259];ring.snapshot(v);assert(v[257]>=v[0]);
  for(int j=1;j<=256;j++)if(v[j]){
   assert((v[j]&7)==1&&((v[j]>>3)&32767)==((v[j]>>18)&32767));
  }
  checks++;
 }while(done<4);
 for(auto&t:th)t.join();assert(ring.count==400000);
 printf("wrappers 65536 push 131072 concurrent 400000 snapshots %d PASS\n",checks);
}
