/* Bounded append-only owned-memory writer. No OS, allocation, hardware, or power calls. */
#include "JournalAPI.h"
static void copy(void *dst,const void *src,size_t n) {
    volatile uint8_t *d=dst;const uint8_t *s=src;for(size_t i=0;i<n;i++)d[i]=s[i];
}
static void zero(void *dst,size_t n) {volatile uint8_t *d=dst;for(size_t i=0;i<n;i++)d[i]=0;}
static int equal(const void *a,const void *b,size_t n) {
    const uint8_t *x=a,*y=b;for(size_t i=0;i<n;i++)if(x[i]!=y[i])return 0;return 1;
}
static int nonzero(const uint8_t *p) {unsigned v=0;for(unsigned i=0;i<16;i++)v|=p[i];return v!=0;}
uint32_t jr_crc(const void *bytes,size_t length) {
    const uint8_t *p=bytes;uint32_t c=~0u;
    for(size_t i=0;i<length;i++){c^=p[i];for(unsigned j=0;j<8;j++)c=(c>>1)^(0xedb88320u&(0u-(c&1)));}return ~c;
}
int jr_uuid(const char *s,size_t n,uint8_t out[16]) {
    if(!s || !out || n!=36)return 0;unsigned k=0;
    for(unsigned i=0;i<36;) {
        if(i==8 || i==13 || i==18 || i==23){if(s[i++]!='-')return 0;continue;}
        unsigned v=0;
        for(unsigned j=0;j<2;j++) {char c=s[i++];unsigned h;
            if(c>='0'&&c<='9')h=(unsigned)(c-'0');else if(c>='a'&&c<='f')h=(unsigned)(c-'a'+10);
            else if(c>='A'&&c<='F')h=(unsigned)(c-'A'+10);else return 0;v=(v<<4)|h;}
        out[k++]=(uint8_t)v;
    }return k==16 && nonzero(out);
}
int jr_header_valid(const JRHeader *h,const uint8_t id[16]) {
    return h && equal(h->magic,"ASJRN003",8) && h->version==3 && h->size==80
        && equal(h->case_id,id,16) && nonzero(h->case_id) && nonzero(h->boot) && nonzero(h->generation)
        && h->record_size==80 && h->capacity==JR_CAPACITY
        && h->crc==jr_crc(h,72) && h->commit==(h->crc^~0u);
}
/* Caller owns busy; every slot is initially zero and is used at most once. */
static void emit(JRWriter *w,uint32_t event,uint32_t state,uint64_t aux) {
    JRRecord r;zero(&r,sizeof(r));copy(r.case_id,w->header.case_id,16);copy(r.boot,w->header.boot,16);copy(r.generation,w->header.generation,16);
    r.sequence=w->next;r.event=event;r.state=state;r.aux=aux;r.crc=jr_crc(&r,72);
    uint8_t *slot=w->page+80+(w->next-1)*80;
    copy(slot,&r,sizeof(r));w->flush(w->context,slot,sizeof(r));
    *(volatile uint32_t*)(slot+76)=r.crc^~0u;w->flush(w->context,slot+76,4);w->next++;
}
int jr_append(JRWriter *w,uint32_t event,uint32_t state,uint64_t aux) {
    if(!w || !w->page || !w->flush || __atomic_load_n(&w->fault,__ATOMIC_ACQUIRE))return 0;
    uint32_t expected=0;
    if(!__atomic_compare_exchange_n(&w->busy,&expected,1,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) {
        __atomic_fetch_add(&w->dropped,1,__ATOMIC_RELAXED);__atomic_store_n(&w->pending,1,__ATOMIC_RELEASE);return 0;
    }
    if(w->next>=JR_CAPACITY) {
        if(w->next==JR_CAPACITY)emit(w,JR_FAULT,JR_UNKNOWN,2);
        __atomic_store_n(&w->fault,1,__ATOMIC_RELEASE);__atomic_store_n(&w->busy,0,__ATOMIC_RELEASE);return 0;
    }
    emit(w,event,state,aux);
    int ok=1;
    if(__atomic_load_n(&w->pending,__ATOMIC_ACQUIRE)) {
        emit(w,JR_FAULT,JR_UNKNOWN,1);__atomic_store_n(&w->fault,1,__ATOMIC_RELEASE);ok=0;
    }
    __atomic_store_n(&w->busy,0,__ATOMIC_RELEASE);return ok;
}
int jr_init(JRWriter *w,void *page,const uint8_t id[16],const uint8_t boot[16],const uint8_t gen[16],JRFlush flush,void *context) {
    if(!w || !page || ((uintptr_t)page&4095) || !flush || !id || !boot || !gen
       || !nonzero(id) || !nonzero(boot) || !nonzero(gen))return 0;
    zero(w,sizeof(*w));w->page=page;w->flush=flush;w->context=context;w->next=1;
    zero(page,JR_PAGE);JRHeader *h=&w->header;copy(h->magic,"ASJRN003",8);h->version=3;h->size=80;
    copy(h->case_id,id,16);copy(h->boot,boot,16);copy(h->generation,gen,16);h->record_size=80;h->capacity=JR_CAPACITY;
    h->crc=jr_crc(h,72);copy(page,h,80);flush(context,page,JR_PAGE);
    h->commit=h->crc^~0u;*(volatile uint32_t*)((uint8_t*)page+76)=h->commit;flush(context,(uint8_t*)page+76,4);
    return jr_append(w,JR_READY,JR_UNKNOWN,0);
}
