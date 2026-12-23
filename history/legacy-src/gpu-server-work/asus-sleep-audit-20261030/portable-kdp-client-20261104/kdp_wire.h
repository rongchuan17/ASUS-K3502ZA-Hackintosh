#ifndef ASUS_KDP_WIRE_H
#define ASUS_KDP_WIRE_H
#include <stddef.h>
#include <stdint.h>

/* Fresh implementation of the documented x86 little-endian KDP v12 wire ABI.
 * No C bitfields, packed dereferences, host pointer size, or Mach SDK ABI. */
enum { KDP_RO_CONNECT=0, KDP_RO_HOSTINFO=2, KDP_RO_VERSION=3,
       KDP_RO_READREGS=7, KDP_RO_READMEM64=20,
       KDP_RO_HEADER=8, KDP_RO_MAX_DATA=1024, KDP_RO_MAX_PACKET=1538 };
static inline uint16_t kr_u16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1]<<8));
}
static inline uint32_t kr_u32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static inline void kr_p16(uint8_t *p,uint16_t v) {p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
static inline void kr_p32(uint8_t *p,uint32_t v) {
    for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(v>>(8*i));
}
static inline void kr_p64(uint8_t *p,uint64_t v) {
    for(unsigned i=0;i<8;i++)p[i]=(uint8_t)(v>>(8*i));
}
static inline int kr_allowed(uint8_t cmd) {
    return cmd==KDP_RO_CONNECT || cmd==KDP_RO_HOSTINFO || cmd==KDP_RO_VERSION ||
           cmd==KDP_RO_READREGS || cmd==KDP_RO_READMEM64;
}
static inline size_t kr_request(uint8_t *p,size_t capacity,uint8_t cmd,uint8_t seq,
                                uint32_t key,uint16_t reply,uint16_t exception,
                                uint64_t address,uint32_t count) {
    size_t n=8;
    if(!kr_allowed(cmd))return 0;
    if(cmd==KDP_RO_CONNECT){if(!reply || !exception)return 0;n=13;}
    if(cmd==KDP_RO_READREGS)n=16;
    if(cmd==KDP_RO_READMEM64){if(!count || count>KDP_RO_MAX_DATA)return 0;n=20;}
    if(capacity<n)return 0;
    p[0]=cmd;p[1]=seq;kr_p16(p+2,(uint16_t)n);kr_p32(p+4,key);
    if(cmd==KDP_RO_CONNECT){
        /* CONNECT ports are network byte order; other integer fields are LE. */
        p[8]=(uint8_t)(reply>>8);p[9]=(uint8_t)reply;
        p[10]=(uint8_t)(exception>>8);p[11]=(uint8_t)exception;p[12]=0;
    }else if(cmd==KDP_RO_READREGS){
        kr_p32(p+8,0);kr_p32(p+12,4); /* stopped x86 saved state, not CPU enumeration */
    }else if(cmd==KDP_RO_READMEM64){kr_p64(p+8,address);kr_p32(p+16,count);}
    return n;
}
enum kr_check {KR_OK,KR_SHORT,KR_LENGTH,KR_NOT_REPLY,KR_COMMAND,KR_SEQUENCE,KR_KEY,KR_SHAPE};
static inline enum kr_check kr_reply(const uint8_t *p,size_t n,uint8_t cmd,
                                     uint8_t seq,uint32_t key,uint32_t requested) {
    if(n<8)return KR_SHORT;
    if(n>KDP_RO_MAX_PACKET || kr_u16(p+2)!=n)return KR_LENGTH;
    if(!(p[0]&0x80))return KR_NOT_REPLY;
    if((p[0]&0x7f)!=cmd)return KR_COMMAND;
    if(p[1]!=seq)return KR_SEQUENCE;
    if(kr_u32(p+4)!=key)return KR_KEY;
    switch(cmd){
    case KDP_RO_CONNECT:return n==12?KR_OK:KR_SHAPE;
    case KDP_RO_VERSION:return n==24?KR_OK:KR_SHAPE; /* padding is not required zero */
    case KDP_RO_HOSTINFO:return n==20?KR_OK:KR_SHAPE;
    case KDP_RO_READREGS:
        if(n<12)return KR_SHAPE;
        return kr_u32(p+8)==0 ? (n==180?KR_OK:KR_SHAPE) : (n==12?KR_OK:KR_SHAPE);
    case KDP_RO_READMEM64:
        if(n<12 || n>12+(size_t)requested || !requested || requested>1024)return KR_SHAPE;
        return kr_u32(p+8)==0 ? (n==12+(size_t)requested?KR_OK:KR_SHAPE) : KR_OK;
    default:return KR_COMMAND;
    }
}
#endif
