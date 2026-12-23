#include "AsusQ9.hpp"
#include <thread>
#include <vector>
#include <atomic>
#include <cstdio>
#include <cassert>
#include <cstring>
using namespace AsusQ9;
static void fixture(){
 init(); assert(!active(0));
 __atomic_store_n(&enabled,true,__ATOMIC_RELEASE);
 assert(active(0)&&active(1)&&active(2)&&!active(3)&&!active(255));
 auto write=[](Kind k,int eng,int ch,unsigned arg,unsigned v,unsigned start,unsigned dur){
   buffer.append(k,eng,ch,arg,v,start,start+dur);};
 write(Stamp,0,1,0,100,10,1);
 write(Push,0,-1,7,0,20,2);write(Submit,0,1,0,8,15,10);
 write(Stamp,1,27,0,500,30,2);write(Push,1,-1,1051,0,45,2);write(Submit,1,27,0,16,40,10);
 write(Wait,0,1,27,500,55,1);write(Stamp,0,1,0,101,60,2);
 write(Push,0,-1,7,0,75,2);write(Submit,0,1,0,32,70,10);
 write(Wait,2,32,27,500,90,1);write(Push,2,-1,6,0,95,2);write(Submit,2,32,0,40,94,8);
 FILE *f=fopen("fixture.bin","wb");assert(f&&fwrite(&buffer,sizeof(buffer),1,f)==1);fclose(f);
}
int main(){
 fixture();
 Journal<8> small{};
 small.append(Wait,3,-1,0,0,1,2);small.append(Push,1,-1,0,0,0,0);
 assert(!small.issued&&!small.dropped);
 small.append(Submit,1,-1,0,0,1,2);small.append(Stamp,0,64,0,0,2,3);
 small.append(Wait,0,0,0,0,2,1);small.append(Wait,2,1,0,0,1,1ull+UINT32_MAX);
 assert(!small.issued && small.dropped==4);
 small.rows[0].seq=Busy|1;small.rows[1].seq=10;
 small.append(Submit,1,63,0,0,1,2);small.append(Wait,0,0,0,0,1,2);
 assert(small.issued==2&&small.dropped==6&&small.rows[0].seq==(Busy|1)&&small.rows[1].seq==10);
 for(unsigned n=3;n<=65536;n++) {
   small.append(Stamp,2,n%64,0,n,n,n+1);
   if(n>10)assert(small.rows[(n-1)%8].seq==n);
   if(n==9)small.rows[0].seq=1;
 }
 assert(small.dropped==8);
 std::atomic<unsigned> ready{0};
 std::vector<std::thread> threads;
 for(unsigned j=0;j<8;j++)threads.emplace_back([j,&ready]{
   ready++;while(ready.load()<8)std::this_thread::yield();
   for(unsigned i=0;i<32768;i++) {
     unsigned token=(j<<16)+i+1;
     buffer.append(Wait,j%3,j,token,token^0x55aa55aa,token,token+j);
   }
 });
 for(auto &t:threads)t.join();
 assert(buffer.issued==262144+13);
 unsigned kept=0;
 for(unsigned i=0;i<8192;i++){
   const auto &r=buffer.rows[i]; assert(!(r.seq&Busy));
   if(r.seq+8192<=buffer.issued)continue;
   assert((r.seq-1)%8192==i && r.begin==r.arg && r.value==(r.arg^0x55aa55aa));
   unsigned j=r.arg>>16;assert(j<8&&r.duration==j&&r.meta==(1u|((j%3)<<8)|(j<<16)));kept++;
 }
 assert(kept+buffer.dropped>=8192);
 printf("PASS 65536 generations, 8 writers, 262144 calls, retained %u drops %llu\n",kept,buffer.dropped);
}
