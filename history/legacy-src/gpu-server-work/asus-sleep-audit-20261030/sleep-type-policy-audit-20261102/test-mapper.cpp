#include <cassert>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iterator>
#include <vector>
#include <cstdio>
#include <sys/mman.h>
#include <unistd.h>
static uint32_t expected(uint32_t type,uint32_t flags,uint32_t capabilities){
    switch(type){
    case 1:return !(flags&0x10000) && (capabilities&1)?0:3;
    case 2:case 7:
        if(flags&0x1000000)return 0;
        return type==7 && !(flags&0x10000) && (capabilities&1)?0:3;
    case 4:case 6:return 5;
    case 5:return 4;
    default:return 3;
    }
}
int main(int argc,char **argv){
    assert(argc==2);std::ifstream file(argv[1],std::ios::binary);assert(file);
    std::vector<uint8_t> code((std::istreambuf_iterator<char>(file)),{});assert(code.size()==0x88);
    const size_t page=size_t(sysconf(_SC_PAGESIZE));assert(page>=4096);
    auto *allocation=static_cast<uint8_t*>(mmap(nullptr,page*3,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0));assert(allocation!=MAP_FAILED);
    // UBSan's function-call check may inspect metadata immediately before a
    // function address. Leave a readable zero prefix before our assembly copy.
    auto *memory=allocation+page;
    std::memcpy(memory,code.data(),code.size());auto *flags=reinterpret_cast<uint32_t*>(memory+page);
    // Relocate only the two RIP-relative LEAs in this detached copy.
    for(size_t offset:{size_t(0x1c),size_t(0x43)}){
        assert(memory[offset]==0x48 && memory[offset+1]==0x8d && memory[offset+2]==0x05);
        const int32_t displacement=int32_t(page-offset-7);std::memcpy(memory+offset+3,&displacement,4);
    }
    assert(mprotect(memory,page,PROT_READ|PROT_EXEC)==0);
    auto native=reinterpret_cast<uint32_t(*)(void*,uint32_t)>(memory);alignas(8) uint8_t object[0x110]={};
    unsigned checked=0;auto check=[&](uint32_t type,uint32_t f,uint32_t cap){
        *flags=f;std::memcpy(object+0x108,&cap,sizeof(cap));assert(native(object,type)==expected(type,f,cap));++checked;
    };
    for(uint32_t type:{0u,1u,2u,3u,4u,5u,6u,7u,8u,0xffffffffu})
        for(uint32_t f:{0u,0x10000u,0x1000000u,0x1010000u,0xffffffffu})
            for(uint32_t cap:{0u,1u,0x38u,0x39u,0xffffffffu})check(type,f,cap);
    uint32_t seed=0xe8731u;
    for(unsigned i=0;i<50000;++i){seed=seed*1664525+1013904223;uint32_t f=seed;seed=seed*1664525+1013904223;check(i%10,f,seed);}
    *flags=0;uint32_t cap=0x38;std::memcpy(object+0x108,&cap,4);assert(native(object,7)==3);
    cap=0x39;std::memcpy(object+0x108,&cap,4);assert(native(object,7)==0);
    assert(munmap(allocation,page*3)==0);
    std::printf("{\"pass\":true,\"native_mapper_executions\":%u,\"type7_cap38_flags0\":3,\"type7_cap39_flags0\":0,\"hardware_io\":false}\n",checked+2);
}
