#include "source/src/NootedGreen/ASUSBcsRunlistPolicy.hpp"
#include <cassert>
#include <cstdio>
using namespace ASUSBcsRunlistPolicy;
int main(){
 assert(decide(5,8,0,0,0,0)==Apply);
 assert(decide(5,8,0,0,0xd8,0xd8)==Apply);
 assert(decide(4,8,0,0,0,0)==WrongScheduler);
 assert(decide(5,0,0,0,0,0)==NoWakeAck);
 assert(decide(5,0xffffffff,0,0,0,0)==NoWakeAck);
 assert(decide(5,8,0xffffffff,0,0,0)==InvalidRead);
 assert(decide(5,8,0,0xffffffff,0,0)==InvalidRead);
 assert(decide(5,8,0,0,0xffffffff,0)==InvalidRead);
 assert(decide(5,8,0x8000,0,0,0)==AlreadyEnabled);
 assert(decide(5,8,8,0,0,0)==UnknownMode);
 assert(decide(5,8,0,0x7001,0,0)==RingNotStopped);
 assert(decide(5,8,0,0,0xd4,0xd8)==RingNotStopped);
 assert(decide(5,8,0,0,0x1000000,0)==RingNotStopped);
 std::puts("PASS: known state accepted; wrong scheduler, missing wake ACK, invalid reads, active/nonempty rings and unknown modes rejected");
}
