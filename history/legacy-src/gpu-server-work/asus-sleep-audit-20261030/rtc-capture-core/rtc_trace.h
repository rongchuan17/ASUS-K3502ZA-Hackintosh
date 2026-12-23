/* Offline prototype. No production port backend or EFI entry point. */
#ifndef ASUS_RTC_TRACE_H
#define ASUS_RTC_TRACE_H
#include <stdint.h>
typedef struct {
    void *context;
    uint8_t (*read8)(void *, uint16_t);
    void (*select8)(void *, uint16_t, uint8_t);
    /* Evidence must come from platform qualification, never sample values. */
    unsigned extended_bank_verified;
    unsigned selector_readback_verified;
} RtcTraceIo;
typedef struct { uint8_t first[8], second[8]; } RtcTraceCapture;
enum { RTC_TRACE_UNQUALIFIED=-2, RTC_TRACE_BAD_API=-1,
       RTC_TRACE_STABLE=0, RTC_TRACE_CHANGED=1 };
int rtc_trace_capture(const RtcTraceIo *, RtcTraceCapture *);
uint32_t rtc_trace_be32(const uint8_t *);
#endif
