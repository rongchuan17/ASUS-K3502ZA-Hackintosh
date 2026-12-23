#include "diagnostic-source/src/NootedGreen/ASUSBcsTrace.hpp"
#include <thread>
#include <vector>
#include <cassert>
#include <cstring>
#include <cstdio>
int main(){
 ASUSBcsTrace::Buffer<256> b;
 std::vector<std::thread> threads;
 for(unsigned j=0;j<8;j++)threads.emplace_back([&,j]{for(unsigned i=0;i<2000;i++)b.append(30,12345,2,32,i,j);});
 for(auto &t:threads)t.join();
 assert(b.next>=256 && b.next<=263);
 for(unsigned i=0;i<256;i++){auto &r=b.events[i];assert(r.begin==i+1 && r.end==i+1 && r.event==30 && r.kind==2 && r.index==32 && r.uptimeNs==12345 && r.value<8);}
 auto before=b;
 for(unsigned i=0;i<10000;i++)b.append(99,0);
 assert(!std::memcmp(&before,&b,sizeof(b)));
 ASUSBcsTrace::Buffer<64> life;life.append(20,100);life.append(21,65000000100ULL,0,0,0,1);
 assert(life.events[1].uptimeNs-life.events[0].uptimeNs==65000000000ULL);
 std::puts("PASS: bounded concurrent writes, no overwrite, independent lifecycle timestamps");
}
