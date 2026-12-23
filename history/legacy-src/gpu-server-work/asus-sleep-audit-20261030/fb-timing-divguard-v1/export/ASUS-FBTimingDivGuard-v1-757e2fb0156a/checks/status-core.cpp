#include <vector>
#include <fstream>
#include <cassert>
#include <cstdio>
#include "ASUSFbtDividePlan.hpp"
static const uint8_t *image;
static size_t imageSize;
static uint32_t installed,errorCode;
struct Status {uint32_t version,bytes,installed,live_bytes_ok,uuid_ok,unwind_ok,error,reserved;};
static Status current(){
    Status s={1,sizeof(Status),__atomic_load_n(&installed,__ATOMIC_ACQUIRE),0,0,0,__atomic_load_n(&errorCode,__ATOMIC_ACQUIRE),0};
    if(!s.installed)return s;
    s.uuid_ok=ASUSFbtDivide::identity(image,imageSize);
    s.unwind_ok=ASUSFbtDivide::unwindValid(image,imageSize);
    s.live_bytes_ok=ASUSFbtDivide::equal(image+ASUSFbtDivide::Site,ASUSFbtDivide::Replacement,sizeof(ASUSFbtDivide::Replacement));
    return s;
}

int main(int argc,char**argv){assert(argc==2);std::ifstream f(argv[1],std::ios::binary);std::vector<uint8_t> raw((std::istreambuf_iterator<char>(f)),{});image=raw.data();imageSize=raw.size();assert(ASUSFbtDivide::commit(raw.data(),raw.size()));installed=1;auto s=current();assert(s.version==1 && s.bytes==32 && s.installed==1 && s.live_bytes_ok && s.uuid_ok && s.unwind_ok && !s.error);raw[ASUSFbtDivide::Site]^=1;assert(!current().live_bytes_ok);raw[ASUSFbtDivide::Site]^=1;raw[ASUSFbtDivide::Clear]^=1;assert(!current().unwind_ok);raw[ASUSFbtDivide::Clear]^=1;raw[0]^=1;assert(!current().uuid_ok);raw[0]^=1;installed=0;assert(!current().installed && !current().live_bytes_ok);puts("PASS: exact production status core accepts live guard and rejects corrupted code, unwind, identity and uninstalled states.");}
