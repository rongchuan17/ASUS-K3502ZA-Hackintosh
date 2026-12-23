#include "qual_core.h"
#include "ProofAPI.h"
#include "KernelCase.h"
static const uint8_t identity[16] = ASUS_KJ_CASE_BYTES;
void asus_proof_fill(void *owned_page) { q_pattern((uint8_t*)owned_page, identity); }
void asus_proof_descriptor(void *out64,uint64_t address,uint32_t line) {
    QDescriptor d; q_make_descriptor(&d,identity,address,line); q_copy(out64,&d,sizeof(d));
}
static int hex_value(char c) {
    if(c>='0' && c<='9')return c-'0';
    if(c>='a' && c<='f')return c-'a'+10;
    if(c>='A' && c<='F')return c-'A'+10;
    return -1;
}
int asus_proof_uuid(const char *text,size_t length,uint8_t out[16]) {
    if(!text || !out || length!=36)return 0;
    unsigned n=0;
    for(unsigned i=0;i<36;) {
        if(i==8 || i==13 || i==18 || i==23) {if(text[i++]!='-')return 0;continue;}
        int a=hex_value(text[i++]),b=hex_value(text[i++]);if(a<0 || b<0 || n>=16)return 0;
        out[n++]=(uint8_t)((a<<4)|b);
    }
    unsigned any=0;for(unsigned i=0;i<16;i++)any|=out[i];return n==16 && any;
}
int asus_proof_range(uint64_t physical,uint64_t length,uint64_t tail,uint64_t tail_length,
                     uintptr_t virtual_address,uint64_t capacity) {
    return q_address(physical) && length>=Q_PAGE && tail==physical+Q_PAGE-1 && tail_length>=1
        && capacity==Q_PAGE && virtual_address && !(virtual_address&(Q_PAGE-1))
        && ((virtual_address>>39)&511)==511;
}
