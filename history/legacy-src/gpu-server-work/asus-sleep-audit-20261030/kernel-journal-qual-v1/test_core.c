/* Real shared guard logic; mocks count every physical read and allocation. */
#include "qual_core.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const uint8_t id[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
typedef struct {
    QMemory maps[2];uint8_t page[Q_PAGE];unsigned reads,claims,releases,maps_called;
    uint64_t map_error,claim_error,free_error;int wrong_address,postmap_bad;size_t stride;
} Mock;
static uint64_t map(void *v,const void **out,size_t *bytes,size_t *stride,uint32_t *version) {
    Mock *m=v;m->maps_called++;*out=m->maps;*bytes=sizeof(QMemory);*stride=m->stride;*version=1;
    if(m->postmap_bad && m->claims)m->maps[0].type=11;
    return m->map_error;
}
static uint64_t claim(void *v,uint64_t *address) {
    Mock *m=v;m->claims++;
    if(m->wrong_address)*address+=Q_PAGE;
    if(!m->claim_error)m->maps[0].type=2;
    return m->claim_error;
}
static uint64_t release(void *v,uint64_t address) {
    Mock *m=v;assert(address==0x2000000);m->releases++;return m->free_error;
}
static uint8_t read_byte(void *v,uint64_t address) {
    Mock *m=v;assert(m->claims==1 && m->maps_called==2 && !m->claim_error && !m->postmap_bad);
    assert(address>=0x2000000 && address<0x2000000+Q_PAGE);m->reads++;return m->page[address-0x2000000];
}
static Mock base(void) {
    Mock m={0};m.maps[0]=(QMemory){7,0,0x1000000,0,0x4000,Q_WB};m.stride=sizeof(QMemory);q_pattern(m.page,id);return m;
}
static uint32_t capture(Mock *m,QDescriptor *d,QReport *r) {
    QOps ops={m,map,claim,release,read_byte};return q_capture(&ops,d,id,r);
}
int main(int argc,char **argv) {
    QDescriptor d;q_make_descriptor(&d,id,0x2000000,64);QReport r;unsigned cases=0;
    assert(q_descriptor_valid(&d,id));
    Mock m=base();assert(capture(&m,&d,&r)==Q_MATCH && m.reads==Q_PAGE && m.releases==1);cases++;
    if(argc==2) {
        r.crc=q_crc(&r,offsetof(QReport,crc));r.commit=r.crc^~0u;
        FILE *out=fopen(argv[1],"wb");assert(out);assert(fwrite(&r,1,sizeof(r),out)==sizeof(r));assert(fclose(out)==0);
    }
    m=base();m.page[123]^=1;assert(capture(&m,&d,&r)==Q_MISMATCH && r.first_bad==123);cases++;
    for(unsigned at=0;at<sizeof(d);at++)for(unsigned bit=0;bit<8;bit++) {
        QDescriptor bad=d;((uint8_t*)&bad)[at]^=1u<<bit;m=base();
        assert(capture(&m,&bad,&r)==Q_DESC_BAD && !m.maps_called && !m.claims && !m.reads);cases++;
    }
    for(unsigned type=0;type<16;type++)if(type!=7) {
        m=base();m.maps[0].type=type;assert(capture(&m,&d,&r)==Q_MAP_STOP && !m.claims && !m.reads);cases++;
    }
    uint64_t badaddresses[]={0,Q_LOW-4096,Q_LOW+1,Q_HIGH,UINT64_MAX-4095};
    for(unsigned i=0;i<sizeof(badaddresses)/sizeof(badaddresses[0]);i++) {
        QDescriptor bad=d;bad.address=badaddresses[i];bad.crc=q_crc(&bad,offsetof(QDescriptor,crc));bad.commit=bad.crc^~0u;
        m=base();assert(capture(&m,&bad,&r)==Q_DESC_BAD && !m.maps_called && !m.reads);cases++;
    }
    uint64_t badattrs[]={0,Q_WB|0x2000,Q_WB|0x20000,Q_WB|0x8000000000000000ULL};
    for(unsigned i=0;i<sizeof(badattrs)/sizeof(badattrs[0]);i++) {
        m=base();m.maps[0].attributes=badattrs[i];assert(capture(&m,&d,&r)==Q_MAP_STOP && !m.claims && !m.reads);cases++;
    }
    m=base();m.map_error=Q_ERROR(5);assert(capture(&m,&d,&r)==Q_MAP_STOP && !m.claims && !m.reads);cases++;
    m=base();m.stride=39;assert(capture(&m,&d,&r)==Q_MAP_STOP && !m.claims && !m.reads);cases++;
    m=base();m.claim_error=Q_ERROR(14);assert(capture(&m,&d,&r)==Q_ALLOC_STOP && !m.reads && !m.releases);cases++;
    m=base();m.wrong_address=1;assert(capture(&m,&d,&r)==Q_ALLOC_STOP && !m.reads && !m.releases);cases++;
    m=base();m.postmap_bad=1;assert(capture(&m,&d,&r)==Q_POSTMAP_STOP && !m.reads && m.releases==1);cases++;
    m=base();m.free_error=Q_ERROR(7);assert(capture(&m,&d,&r)==Q_FREE_STOP && m.reads==Q_PAGE);cases++;
    QMemory found, maps[2]={{7,0,0x1000000,0,0x4000,Q_WB},{7,0,0x2000000,0,1,Q_WB}};
    assert(q_map_gate(maps,sizeof(maps),sizeof(QMemory),1,0x2000000,7,&found)==Q_GATE_OVERLAP);cases++;
    maps[0].pages=UINT64_MAX;assert(q_map_gate(maps,sizeof(maps[0]),sizeof(QMemory),1,0x2000000,7,&found)==Q_GATE_LAYOUT);cases++;
    m=base();assert(q_choose_seed(m.maps,sizeof(QMemory),sizeof(QMemory),1)==0x3000000);cases++;
    assert(!q_address(0) && !q_address(Q_HIGH) && !q_address(Q_LOW+1));cases++;
    printf("{\"checks\":%u,\"passed\":true,\"hardware_tested\":false,\"physical_reads_on_rejected_gates\":0}\n",cases);
    return 0;
}
