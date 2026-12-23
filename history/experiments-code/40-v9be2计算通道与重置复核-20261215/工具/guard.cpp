#include <cassert>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <random>
#define ASUSCsbSemWaitFix Old
#include "ASUSCsbSemWaitFix.hpp"
#undef ASUSCsbSemWaitFix
#undef ASUS_CSB_SEM_WAIT_FIX_HPP
#include "../候选/kernel-ccs40/source/ASUSCsbSemWaitFix.hpp"
namespace New=ASUSCsbSemWaitFix;
struct alignas(64) Data { unsigned char b[0x2000]; };
static Data cs,acc,desc,el,ctx,buf,img,chan,task,stamp,base;
template<class T>void put(Data &d,size_t p,T x){assert(p+sizeof(x)<=sizeof(d));memcpy(d.b+p,&x,sizeof(x));}
static void init(int eng){
 put(cs,16,acc.b); put(cs,40,desc.b); put(desc,0,uint8_t(eng)); put(cs,48,el.b); put(el,0,ctx.b);
 put(ctx,0x98,buf.b); put(buf,0x20,uint64_t(0x2000)); put(buf,0x38,img.b);
 unsigned n=Old::engineBaseForType(eng);put(img,0x1010,n+0x34);put(img,0x1018,n+0x30);
 put(ctx,0xb8,chan.b);put(chan,0x20,28u);put(acc,0x150,task.b);put(task,0x288,stamp.b);put(stamp,0x38,base.b);
}
struct Input {unsigned head=16,tail=64,image=128,wait=32,target=100,done=100,id=132,event=24,settle=0;};
struct Result {unsigned action,time,x,y;};
template<typename State>Result run(State &s,Input i){
 put(img,0x1014,i.head);put(img,0x101c,i.image);put(el,8,i.tail);put(ctx,0x7c,i.id);
 put(base,(64+28)*64,i.target);put(base,(64+28)*64+4,uint16_t(i.wait));if(i.wait<64)put(base,i.wait*64,i.done);
 unsigned ev[]={i.event,0xa0000000u|(i.id<<5)},out[2]={},us=0;
 auto ok=[](uint64_t p){return p!=0;};auto delay=[&](unsigned n){us+=n;if(i.settle==us)put(img,0x1014,i.tail);};
 auto action=inspectAndPatchActiveToIdle(cs.b,ev,out,s,ok,delay);
 assert(us<=10);if(unsigned(action))assert(out[0]==0x888&&out[1]==ev[1]);
 return {unsigned(action),us,out[0],out[1]};
}
void scenario(int mode){
 Old::State o{}; New::State n{};Input i;unsigned left=0,right=0;
 for(unsigned j=0;j<64;j++){
  if(mode&1)i.image=128+8*j;
  if(mode&2)i.tail=64+8*j;
  if(mode&4)i.wait=32+(j%2);
  if(mode&8)i.head=16+4*j;
  if(mode==2||mode==6)i.image=2048;
  if(mode&8){i.tail=1024;i.image=2048;}
  auto a=run(o,i),b=run(n,i);left+=a.action;right+=b.action;assert(a.time==b.time);
  unsigned cap=(mode&8)?64:(mode&6)?12:4;
  assert(b.action==(j<cap));
 }
 printf("mode=%d orig=%u candidate=%u native_fallback=%u\n",mode,left,right,64-right);
}
int main(){
 init(1);
 for(int i=0;i<9;i++)scenario(i);
 std::mt19937 rng(4086);
 for(unsigned e=0;e<6;e++){
  init(e);Old::State o{}; New::State n{};
  for(int j=0;j<50000;j++){
   Input i; i.id=(j/39)%5;i.head=16+4*((j/47)%5);i.wait=rng()%3+32;
   if(e!=1){i.tail+=4*(rng()%8);i.image+=4*(rng()%8);}
   switch(rng()%40){
    case 0:i.settle=10;break;case 1:i.event=0x888;break;case 2:i.wait=28;break;
    case 3:i.done=99;break;case 4:i.wait=64;break;case 5:i.target=0;break;
    case 6:i.head=i.tail;break;case 7:i.head=i.image;break;case 8:i.target=0xfffffffe;i.done=1;break;
   }
   Result a=run(o,i),b=run(n,i);assert(a.action==b.action&&a.time==b.time&&a.x==b.x&&a.y==b.y);
   if(i.event==0x888||i.head==i.tail||i.head==i.image)assert(!a.action&&!a.time);
   if(i.settle)assert(!a.action&&a.time==10);
   if(i.wait==28||i.wait>=64||i.target==0)assert(!a.action);
   if(e!=1)assert(sizeof(o)==sizeof(n)&&memcmp(&o,&n,sizeof(o))==0);
  }
 }
 init(1);New::State n{};Input i;
 for(int j=0;j<4;j++)assert(run(n,i).action);
 assert(!run(n,i).action);i.tail=68;assert(run(n,i).action);i.id++;assert(run(n,i).action);
 for(unsigned j=0;j<512;j++){i.done=99;i.image+=4;assert(run(n,i).action);}
 puts("equivalent calls=300000 other_engines=250000 stable_CCS=50000 unsignaled=512 PASS");
}
