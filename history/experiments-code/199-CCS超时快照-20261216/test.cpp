#include "AsusW2.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace AsusW2;
struct Stamp{uint64_t time=100000,flags=5ull<<23,scheduler=1,schedulerVtable=2;unsigned valid=3;};
int main(){
 Stamp v;
 unsigned calls=0,fail=0,change=0,mask=0,wp=0,bank=0;
 auto read=[&](uint64_t obj,uint64_t off,auto &out){
  unsigned i=++calls;
  if(fail==i)return false;
  uint64_t val=0;
  if(obj==1&&off==0xca8)val=2;
  else if(obj==2&&off==0x28)val=3;
  else if(obj==3&&off==0)val=1;
  else if(obj==2&&off==0x68)val=4096;
  else if(obj==2&&off==0x50)val=bank;
  else if(obj==2&&off==0x1c04)val=4;
  else if(obj==2&&off==0x1c40)val=10;
  else if(obj==4096&&off==0xbc)val=wp;
  else if(obj==4096&&off==0x40){
   assert(sizeof(out)==48);uint64_t a[6]={1,2,3,4,0x3ff8000006c0029ULL,6};
   if(i==change)a[5]++;memcpy(&out,a,sizeof(out));return true;
  }else if(obj==2&&off==0x30){
   assert(sizeof(out)==32);uint64_t a[4]={};
   for(int j=0;j<4;j++)if(mask&(1u<<j))a[j]=0xff00+j;
   if(i==change)a[2]++;memcpy(&out,a,sizeof(out));return true;
  }else assert(false);
  if(change==i)val++;
  assert(sizeof(out)<=8);memcpy(&out,&val,sizeof(out));return true;
 };
 auto sample=[&](){calls=0;Sample s{};observe(s,v,2,read);return s;};
 for(mask=0;mask<16;mask++)for(bank=0;bank<2;bank++)for(wp=0;wp<256;wp++){
  auto s=sample();assert(s.status==3&&s.occupied==mask&&s.wp==wp&&s.head==4&&s.bank==bank&&s.progress==10);
 }
 unsigned count=calls;
 mask=1;wp=5;bank=0;
 for(fail=1;fail<=count;fail++)assert(sample().status!=3);
 fail=0;
 for(change=11;change<=count;change++)assert(sample().status!=3);
 change=0;bank=2;assert(sample().status!=3);bank=0;
 v.flags|=128;assert(sample().status==0&&calls==0);v.flags^=128;
 v.schedulerVtable=3;assert(sample().status==0&&calls==0);v.schedulerVtable=2;
 assert(!begin(27,0,1));enabled=true;assert(!begin(36,0,1));
 for(unsigned i=1;i<=8;i++){
  auto *r=begin(27,0,i);assert(r&&r->seq==i&&!r->end&&buffer.count==i-1);
  r->before=sample();v.time+=100;r->after=sample();finish(*r,0);
  assert(r->end==i&&buffer.count==i);
 }
 assert(!begin(32,0,9));
 auto f=fopen("fixture.bin","wb");assert(f&&fwrite(&buffer,sizeof(buffer),1,f)==1);fclose(f);
 printf("8192 stable cases, %u read failures, %u changed reads PASS\n",count,count-10);
}
