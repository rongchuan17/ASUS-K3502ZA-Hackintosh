#include "ASUSBcsCsbSettle.hpp"
#include <cstdio>
#include <cassert>
int main(){
 unsigned e,j,a,b,c,d,N=0,faults=0,total=0;
 while(scanf("%u%u%u%u%u%u",&e,&j,&a,&b,&c,&d)==6){
  unsigned mem[64]={},rd=0,us=0;
  assert(j<6 && (e==0||e==2));
  unsigned o=16+j*2,prev=16+2*((j+5)%6);
  mem[47]=j;mem[o]=c;mem[o+1]=d;mem[prev]=a;mem[prev+1]=b;
  auto read=[&](unsigned x){rd++;return mem[x/4];};
  auto wait=[&](unsigned x){us+=x;};
  auto p=e==2?ASUSBcsCsbSettle::inspect(e,true,j,c,d,read,wait):ASUSRcsCsbSettle::inspect(e,true,j,c,d,read,wait);
  if((a>>15)==(d>>15)){assert(!p.result && !us && rd<=1);N++;total+=rd;}
  else{assert(e==0 && p.result==2 && us==8);faults++;}
 }
 assert(N==2050 && faults==1);
 printf("%u matched pairs: no extra delay, %u previous dword reads. Only known RCS 1910/1914 timed out.\n",N,total);
}
