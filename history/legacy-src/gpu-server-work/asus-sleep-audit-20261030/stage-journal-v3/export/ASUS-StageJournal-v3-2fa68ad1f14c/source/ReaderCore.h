#pragma once
#include "qual_core.h"
#include "JournalAPI.h"
typedef struct __attribute__((packed)) {QDescriptor descriptor;JRHeader header;} JRInput;
typedef struct __attribute__((packed)) {
    uint8_t magic[8];uint32_t version,size;uint8_t case_id[16];JRInput input;
    uint32_t outcome,flags;uint64_t map_status,allocation_status,free_status,allocated_address;
    uint32_t gate,first_bad,observed_crc,target_type;uint64_t attributes;
    uint8_t page[Q_PAGE];uint32_t crc,commit;
} JRReport;
_Static_assert(sizeof(JRInput)==144 && sizeof(JRReport)==4344,"stage reader ABI");
static inline void jr_make_input(JRInput *out,const JRHeader *h,uint64_t physical,uint32_t line) {
    QDescriptor *d=&out->descriptor;q_copy(d->magic,"ASJSD003",8);d->version=3;d->size=64;q_copy(d->case_id,h->case_id,16);
    d->address=physical;d->page_size=4096;d->cache_line=line;d->page_crc=q_crc(h,80);d->reserved=0;
    d->crc=q_crc(d,56);d->commit=d->crc^~0u;q_copy(&out->header,h,80);
}
static inline int jr_input_valid(const JRInput *in,const uint8_t id[16]) {
    const QDescriptor *d=&in->descriptor;
    return q_equal(d->magic,"ASJSD003",8) && d->version==3 && d->size==64 && q_equal(d->case_id,id,16)
        && q_address(d->address) && d->page_size==4096 && d->cache_line>=16 && d->cache_line<=256
        && !(d->cache_line&(d->cache_line-1)) && !d->reserved && d->crc==q_crc(d,56) && d->commit==(d->crc^~0u)
        && jr_header_valid(&in->header,id) && d->page_crc==q_crc(&in->header,80);
}
static inline void jr_init_report(JRReport *r,const JRInput *in,const uint8_t id[16]) {
    for(size_t i=0;i<sizeof(*r);i++)((uint8_t*)r)[i]=0;
    q_copy(r->magic,"ASJSRD03",8);r->version=3;r->size=sizeof(*r);q_copy(r->case_id,id,16);r->input=*in;
    r->first_bad=~0u;r->map_status=r->allocation_status=r->free_status=Q_ERROR(6);
}
static inline uint32_t jr_capture(QOps *ops,const JRInput *in,const uint8_t id[16],JRReport *r) {
    const void *map=0;size_t bytes=0,stride=0;uint32_t version=0;QMemory found={0};jr_init_report(r,in,id);
    if(!jr_input_valid(in,id))return r->outcome=Q_DESC_BAD;
    r->map_status=ops->map(ops->context,&map,&bytes,&stride,&version);
    if(r->map_status)return r->outcome=Q_MAP_STOP;
    r->gate=q_map_gate(map,bytes,stride,version,in->descriptor.address,7,&found);
    r->target_type=found.type;r->attributes=found.attributes;if(r->gate)return r->outcome=Q_MAP_STOP;
    uint64_t address=in->descriptor.address;r->allocation_status=ops->claim(ops->context,&address);r->allocated_address=address;
    if(r->allocation_status || address!=in->descriptor.address)return r->outcome=Q_ALLOC_STOP;
    r->flags|=Q_CLAIMED;r->map_status=ops->map(ops->context,&map,&bytes,&stride,&version);
    r->gate=r->map_status?Q_GATE_LAYOUT:q_map_gate(map,bytes,stride,version,address,2,&found);
    if(r->map_status || r->gate)r->outcome=Q_POSTMAP_STOP;
    else {
        for(unsigned i=0;i<4096;i++)r->page[i]=ops->read_byte(ops->context,address+i);
        r->flags|=Q_READ;r->observed_crc=q_crc(r->page,4096);
        for(unsigned i=0;i<80;i++)if(r->page[i]!=((const uint8_t*)&in->header)[i]){r->first_bad=i;break;}
        if(r->first_bad==~0u){r->flags|=Q_EQUAL;r->outcome=Q_MATCH;}else r->outcome=Q_MISMATCH;
    }
    r->free_status=ops->release(ops->context,address);
    if(!r->free_status)r->flags|=Q_FREED;else r->outcome=Q_FREE_STOP;return r->outcome;
}
