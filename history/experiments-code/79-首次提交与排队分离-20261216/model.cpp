#include <cstdint>
#include <cassert>
#include <vector>
#include <utility>
#include <cstring>
#include <cstdio>
#include <thread>
#include <atomic>
using namespace std;
#define GGTT_PTE_LO(i) (0x800000+(i)*8)
#define GGTT_PTE_HI(i) (GGTT_PTE_LO(i)+4)
static uint64_t fakeClock;
uint64_t mach_absolute_time(){return ++fakeClock;}
void absolutetime_to_nanoseconds(uint64_t x,uint64_t*p){*p=x;}
struct Dev{
 uint32_t pages[3][128]{},regs[2]{1,33},temp[128]{};
 volatile uint32_t *aperturePtr=temp; size_t apertureLen=4096;
 unsigned current=0,flush=0,fence=0,mappedLogs=0,logs=0,flags=0;
 vector<pair<uint32_t,uint32_t>> writes;
 void setApertureIfNecessary(){}
 void log(){logs++;mappedLogs+=current!=0;}
 uint32_t readReg32(uint32_t addr){
  switch(addr){
  case GGTT_PTE_LO(0):return regs[0];case GGTT_PTE_HI(0):return regs[1];
  case GGTT_PTE_LO(0x19):return flags&1?0:5;case GGTT_PTE_HI(0x19):return 35;
  case GGTT_PTE_LO(0x41):return flags&2?0:3;case GGTT_PTE_HI(0x41):return 34;
  case 0x2038:return flags&4?0:12345;case 0x203C:case 0x2040:return 456;
  default:abort();
  }
 }
 void writeReg32(uint32_t addr,uint32_t val){
  writes.emplace_back(addr,val);
  if(addr==GGTT_PTE_LO(0)){regs[0]=val;return;}
  if(addr==GGTT_PTE_HI(0)){regs[1]=val;return;}
  assert(addr==0x101008&&val==1);
  memcpy(pages[current],temp,sizeof(temp));current=regs[0]>>1;
  assert(current<3&&regs[1]==33+current);memcpy(temp,pages[current],sizeof(temp));
 }
};
#define SYSLOG(...) cb->log()
#define IOLog(...) cb->log()
#include "versions.h"
static unsigned rng=576;
unsigned nextVal(){rng=rng*1664525+1013904223;return rng;}
int main(){
 uint32_t vals[]={0x00ffffff,0x00bfbfbf,0x11001005,0x11001003,0,~0u,0x11000005,0x11001000};
 unsigned long logs[2]{},hot[2]{};
 for(unsigned mode=0;mode<2;mode++)for(unsigned t=0;t<32768;t++){
  Dev u;u.flags=(t>>6)%8;
  for(auto &page:u.pages)for(auto &x:page)x=nextVal();
  u.pages[1][1]=(t%3)?vals[t%8]:nextVal();u.pages[2][1]=(t%3)?vals[(t>>3)%8]:nextVal();
  memcpy(u.temp,u.pages[0],sizeof(u.temp));
  if(t%17==0)u.apertureLen=0;
  Dev v=u;v.aperturePtr=v.temp;
  if(mode){oldSlot(&u);newSlot(&v);}else{oldInit(&u);newInit(&v);}
  assert(!memcmp(u.pages,v.pages,sizeof(v.pages))&&!memcmp(u.temp,v.temp,sizeof(v.temp)));
  assert(u.writes==v.writes&&u.flush==v.flush&&u.fence==v.fence);
  assert(!u.current&&!v.current&&!v.mappedLogs);
  logs[0]+=u.logs;logs[1]+=v.logs;hot[0]+=u.mappedLogs;hot[1]+=v.mappedLogs;
 }
 printf("65536 equal page images, writes, flushes, fences, mappings. logs %lu/%lu mapped %lu/%lu\n",logs[0],logs[1],hot[0],hot[1]);
 AsusCtxPhase d={};vector<thread> threads;
 for(int j=0;j<8;j++)threads.emplace_back([&]{for(int i=0;i<10000;i++)d.record(10,13,20,i%2==0,i%5==0);});
 for(auto&t:threads)t.join();
 assert(d.calls==80000&&d.elapsedNs==800000&&d.flushNs==240000&&d.repairs==40000&&d.invalid==16000);
 printf("8 threads x 10000 counter checks PASS\n");
}
