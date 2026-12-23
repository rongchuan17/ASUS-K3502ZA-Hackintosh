#include "ProofAPI.h"
#include "qual_core.h"
#include "KernelCase.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(int argc,char **argv) {
    unsigned checks=0;uint8_t uuid[16];
    const char *valid="5CC68C85-30E8-465D-A825-05097AF43ACA";
    assert(asus_proof_uuid(valid,36,uuid));checks++;
    assert(!asus_proof_uuid("00000000-0000-0000-0000-000000000000",36,uuid));checks++;
    assert(!asus_proof_uuid(valid,35,uuid) && !asus_proof_uuid(NULL,36,uuid));checks++;
    char bad[37];for(unsigned i=0;i<36;i++) {memcpy(bad,valid,37);bad[i]='!';assert(!asus_proof_uuid(bad,36,uuid));checks++;}
    const uint64_t p=0x2000000,va=0xffffff8000400000ULL;
    assert(asus_proof_range(p,4096,p+4095,1,va,4096));checks++;
    assert(!asus_proof_range(p+1,4096,p+4096,1,va,4096));checks++;
    assert(!asus_proof_range(p,4095,p+4095,1,va,4096));checks++;
    assert(!asus_proof_range(p,4096,p+8191,1,va,4096));checks++;
    assert(!asus_proof_range(p,4096,p+4095,0,va,4096));checks++;
    assert(!asus_proof_range(p,4096,p+4095,1,va+1,4096));checks++;
    assert(!asus_proof_range(p,4096,p+4095,1,0x1000,4096));checks++;
    assert(!asus_proof_range(p,4096,p+4095,1,va,8192));checks++;
    uint8_t page[4096];QDescriptor d;const uint8_t identity[16]=ASUS_KJ_CASE_BYTES;
    asus_proof_fill(page);asus_proof_descriptor(&d,p,64);
    assert(q_descriptor_valid(&d,identity) && q_crc(page,4096)==d.page_crc);checks++;
    if(argc==2) {
        FILE *file=fopen(argv[1],"wb");assert(file);
        assert(fwrite("MOCKONLY",1,8,file)==8 && fwrite(&d,1,64,file)==64 && fwrite(page,1,4096,file)==4096);
        assert(fclose(file)==0);
    }
    printf("{\"proof_policy_checks\":%u,\"passed\":true,\"hardware_tested\":false}\n",checks);return 0;
}
