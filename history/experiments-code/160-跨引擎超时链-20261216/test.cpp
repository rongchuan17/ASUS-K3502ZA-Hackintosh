#include "ASUSWaitMap.hpp"
#include <cassert>
#include <cstdio>
#include <map>
using namespace ASUSWaitMap;
struct Stamp {uint64_t time=42, machine=1,scheduler=2,accelerator=3,schedulerVtable=4,flags=5ull<<23;unsigned valid=15,count=64;};
int main(){
 assert(!begin(32,3,2)); enabled=true;assert(!begin(36,3,2));
 unsigned total=0,peak=0;
 for(unsigned i=0;i<36;i++)for(unsigned j=0;j<64;j++)for(unsigned mode=0;mode<10;mode++){
  Stamp s;
  using K=std::pair<uint64_t,uint64_t>;
  std::map<K,uint64_t> m{{{1,40},5},{{3,0x150},6},{{6,0x288},7},{{7,0x38},8192}};
  unsigned eng=i<24?0:i<32?1:2;
  for(unsigned e=0;e<3;e++){
   m[{2,0xca0+8*e}]=10+e;m[{10+e,40}]=20+e;m[{20+e,0}]=e;
   m[{10+e,0x3c0}]=e==eng?1ull<<i:0;m[{10+e,0x240}]=1ull<<i;
  }
  for(unsigned k=0;k<64;k++){
   m[{5,k*8}]=8192+64*k;m[{8192+64*k,0}]=k==32?322352:3329;
   m[{1,0x104+k*24}]=k==32?322353:3331;
  }
  K hw{8192,(64+i)*64},sw{10+eng,0x1408+i*32},mask{10+eng,0x3c0};
  m[hw]=(uint64_t(j)<<32)|3331;m[sw]=(3331ull<<32)|0x10000|j;
  if(mode==1)m[sw]^=0x10000;
  if(mode==2)m[sw]^=1;
  if(mode==3)m[sw]^=1ull<<32;
  if(mode==4)m[{5,j*8}]+=8;
  if(mode==5)s.count=65;
  if(mode==6)m[mask]=0;
  unsigned reads=0;
  auto rd=[&](uint64_t a,uint64_t b,auto &v){
    reads++;K key{a,b};auto q=m.find(key);if(q==m.end())return false;
    v=q->second;
    if((mode==7&&key==hw)||(mode==8&&key==sw))q->second++;
    if(mode==9&&key==mask)q->second=0;
    return true;
  };
  auto r=begin(i,3,++total);assert(r);
  observe(r->before,s,4,rd);
  if(reads>peak)peak=reads;
  for(unsigned k=0;k<36;k++){
   auto l=r->before.lanes[k];
   assert(bool(l.valid&16)==(k==i&&i!=j&&!mode));
   if(l.valid&16)assert(l.valid==31 && l.target==j && l.needed==3331 && l.targetDone==(j==32?322352:3329));
  }
  if(i==32&&j==27&&!mode){
    auto l=r->before.lanes[i];assert(l.sent==322353&&l.done==322352);
    observe(r->after,s,4,rd);assert(r->after.lanes[i].valid==31);
  }
  finish(*r,3,false);assert(r->published==total && r->end==total);
  if(i==32&&j==27&&!mode){FILE *fp=fopen("fixture.bin","wb");assert(fp && fwrite(&buffer,sizeof(buffer),1,fp)==1);fclose(fp);}
 }
 assert(buffer.records[3].end==4 && buffer.next==total);
 printf("%u cases OK, peak reads in single-waiter test %u\n",total,peak);
}
