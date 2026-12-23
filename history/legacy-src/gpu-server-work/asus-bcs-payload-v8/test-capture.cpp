#include "source/src/NootedGreen/ASUSBcsBatchTrace.hpp"
#include <cassert>
#include <cstring>
#include <cstdio>
#include <initializer_list>
using namespace ASUSBcsBatchTrace;
constexpr uint64_t rb=0xffff800001000000ull,cx=0xffff800002000000ull,cp=0xffff800003000ff0ull;
static uint8_t ring[0x900],ctx[0x100],payload[512];static int mode;static unsigned payloadCalls;
template<class T>void put(uint8_t *p,unsigned offset,T value){memcpy(p+offset,&value,sizeof(T));}
static uint64_t copy(uint64_t src,uint64_t dst,uint64_t n){
 uint8_t *data=nullptr;uint64_t off=0,length=0;
 if(src>=rb&&src<rb+sizeof(ring)){data=ring;off=src-rb;length=sizeof(ring);}
 else if(src>=cx&&src<cx+sizeof(ctx)){data=ctx;off=src-cx;length=sizeof(ctx);}
 else if(src>=cp&&src<cp+sizeof(payload)){data=payload;off=src-cp;length=sizeof(payload);payloadCalls++;}
 if(!data||off+n>length)return 0;
 uint64_t count=(mode==1&&data==payload)?n/2:n;
 memcpy(reinterpret_cast<void *>(dst),data+off,count);
 if(data==payload&&mode==2)put<uint32_t>(ring,0x8a0,2);
 if(data==payload&&mode==3)put<uint32_t>(ring,0x64,0xc4);
 if(data==payload&&mode==4)put<uint32_t>(ring,0xa0,4);
 return count;
}
static Record run(){Record r={};r.status=capture(r,rb,copy);return r;}
static void setup(){memset(ring,0,sizeof(ring));memset(ctx,0,sizeof(ctx));memset(payload,0,sizeof(payload));
 mode=0;payloadCalls=0;put<uint8_t>(ring,0x40,2);put<uint32_t>(ring,0x38,32);put<uint64_t>(ring,0x20,cx);
 put<uint8_t>(ctx,0x6c,2);put<uint32_t>(ctx,0x7c,6);put<uint32_t>(ring,0x64,0xc0);put<uint32_t>(ring,0x8a0,1);
 NativeEntry e={3,0,0x41588000,cp,12,0};memcpy(ring+0xa0,&e,sizeof(e));
 for(unsigned i=0;i<48;i++)payload[i]=i;
}
int main(){
 setup();auto r=run();assert(r.status==Complete&&r.metadataStable&&r.copiedBytes==48&&r.slot==0);assert(!memcmp(r.payload,payload,48));
 assert(payloadCalls==1);for(unsigned i=0;i<48;i++)assert(payload[i]==i);
 setup();mode=1;r=run();assert(r.status==PartialCopy&&r.copiedBytes==24);
 for(int m=2;m<=4;m++){setup();mode=m;r=run();assert(r.status==MetadataChanged&&!r.metadataStable);}
 setup();put<uint32_t>(ring,0x8a0,64);r=run();assert(r.status==BadHistory&&!payloadCalls);
 setup();put<uint32_t>(ctx,0x7c,7);r=run();assert(r.status==WrongContext&&!payloadCalls);
 setup();put<uint32_t>(ring,0xa0,2);r=run();assert(r.status==NotTarget&&!payloadCalls);
 for(uint32_t n: {0u,1u,4097u,UINT32_MAX}){setup();put<uint32_t>(ring,0xb8,n);r=run();assert(r.status==BadPayloadRange&&!payloadCalls);}
 setup();put<uint32_t>(ring,0xb8,65);r=run();assert(r.status==Complete&&r.copiedBytes==256&&r.declaredWords==65);
 setup();put<uint64_t>(ring,0xb0,cp+sizeof(payload));r=run();assert(r.status==PartialCopy&&r.copiedBytes==0);
 setup();put<uint64_t>(ring,0xb0,UINT64_MAX-3);r=run();assert(r.status==BadPayloadRange&&!payloadCalls);
 setup();put<uint32_t>(ring,0x8a0,0);memcpy(ring+0xa0+63*32,ring+0xa0,32);r=run();assert(r.status==Complete&&r.slot==63);
 assert(!kernelRange(0,4)&&!kernelRange(UINT64_MAX,4)&&!kernelRange(cp,0)&&!kernelRange(cp,1025));
 assert(kernelRange(cp,256));Buffer b;auto *entry=b.reserve();assert(entry&&entry->begin==1&&!b.reserve());Buffer::commit(*entry);assert(entry->end==1);
 puts("capture: payload unchanged, 64-slot wrap, count bounds, overflow/unmapped/partial reads, metadata mutation and once-only ABI: PASS");
}
