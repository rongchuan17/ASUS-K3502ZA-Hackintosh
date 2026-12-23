#include "ASUSGtFreqPolicy.hpp"
#include <cassert>
#include <cstdio>
int main(){
 using namespace ASUSGtFreqPolicy;
 State s{}; Config c{};
 for(unsigned i=0;i<6;i++){
 auto f=selectAdaptiveFloorMhz(s,c,1ULL+i*201000000ULL,1,0,9000000);
 printf("%u ",f);assert(f==1500);
 }
 for(unsigned i=6;i<10;i++)selectAdaptiveFloorMhz(s,c,1ULL+i*201000000ULL,1,0,0);
 assert(s.curFloorMhz==600);puts("idle OK");
}
