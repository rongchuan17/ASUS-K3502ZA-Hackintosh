#include "rtc_trace.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct {
    uint8_t selector, original, data[8];
    unsigned reads, writes, restore_count;
    int mutate;
} Mock;
static uint8_t read8(void *ctx, uint16_t port) {
    Mock *m=ctx;
    assert(port==0x72 || port==0x73);
    if (port==0x72) return m->selector;
    unsigned index=m->selector & 0x7fu;
    assert(index>=0x30 && index<=0x37);
    uint8_t value=m->data[index-0x30];
    if (m->mutate && m->reads>=8) value^=1;
    m->reads++;
    return value;
}
static void select8(void *ctx, uint16_t port, uint8_t value) {
    Mock *m=ctx;
    assert(port==0x72); /* A write to CMOS data port is a test failure. */
    assert((value&0x80)==(m->original&0x80));
    if (m->writes%9==8) {
        assert(value==m->original);
        m->restore_count++;
    } else assert((value&0x7f)==0x30+m->writes%9);
    m->selector=value;
    m->writes++;
}
int main(void) {
    for (unsigned saved=0; saved<256; ++saved) {
        for (unsigned pattern=0; pattern<3; ++pattern) {
            Mock m={0}; m.original=m.selector=(uint8_t)saved;
            for (unsigned i=0;i<8;++i)
                m.data[i]=pattern==0?0:pattern==1?255:(uint8_t)(i+1);
            RtcTraceIo io={&m,read8,select8,1,1};RtcTraceCapture c;
            assert(rtc_trace_capture(&io,&c)==RTC_TRACE_STABLE);
            assert(m.reads==16 && m.writes==18 && m.restore_count==2);
            assert(m.selector==saved && memcmp(c.first,m.data,8)==0);
            m.reads=m.writes=m.restore_count=0;m.mutate=1;
            assert(rtc_trace_capture(&io,&c)==RTC_TRACE_CHANGED);
            assert(m.selector==saved && m.restore_count==2);
        }
    }
    RtcTraceCapture c;RtcTraceIo bad={0};
    assert(rtc_trace_capture(0,&c)==RTC_TRACE_BAD_API);
    assert(rtc_trace_capture(&bad,&c)==RTC_TRACE_BAD_API);
    assert(rtc_trace_capture(&bad,0)==RTC_TRACE_BAD_API);
    for (unsigned a=0;a<3;++a) for (unsigned b=0;b<3;++b) {
        if (a==1 && b==1) continue;
        Mock m={0};RtcTraceIo io={&m,read8,select8,a,b};
        memset(&c,0xa5,sizeof(c));
        assert(rtc_trace_capture(&io,&c)==RTC_TRACE_UNQUALIFIED);
        assert(m.reads==0 && m.writes==0);
        for (unsigned i=0;i<8;++i)
            assert(c.first[i]==0xa5 && c.second[i]==0xa5);
    }
    const uint8_t v[8]={0x12,0x34,0x56,0x78,0xab,0xcd,0xef,0x1f};
    assert(rtc_trace_be32(v)==0x12345678);
    assert(rtc_trace_be32(v+4)==0xabcdef1f);
    puts("PASS: 1536 simulated captures plus 8 qualification failures with zero I/O; selector restoration, fixed offsets, no data writes, torn samples, zero/FF and byte order checked. Hardware tests: 0.");
}
