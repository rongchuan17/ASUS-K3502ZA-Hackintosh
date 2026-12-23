#include "rtc_trace.h"
/* Conventional extended bank only; target-machine qualification still required.
 * Deliberately cannot select bank 0, status C, checksum or arbitrary offsets.
 * Caller must serialize access; restoring a selector is not a lock against SMM.
 */
static void snapshot(const RtcTraceIo *io, uint8_t out[8]) {
    const uint8_t saved = io->read8(io->context, 0x72);
    for (unsigned i=0; i<8; ++i) {
        io->select8(io->context, 0x72,
                    (uint8_t)((saved & 0x80u) | (0x30u+i)));
        out[i] = io->read8(io->context, 0x73);
    }
    io->select8(io->context, 0x72, saved);
}
int rtc_trace_capture(const RtcTraceIo *io, RtcTraceCapture *out) {
    if (!io || !out || !io->read8 || !io->select8) return RTC_TRACE_BAD_API;
    if (io->extended_bank_verified!=1 || io->selector_readback_verified!=1)
        return RTC_TRACE_UNQUALIFIED;
    snapshot(io, out->first);
    snapshot(io, out->second);
    for (unsigned i=0; i<8; ++i)
        if (out->first[i]!=out->second[i]) return RTC_TRACE_CHANGED;
    /* STABLE means repeatable bytes only. Zero/FF are not success indicators. */
    return RTC_TRACE_STABLE;
}
uint32_t rtc_trace_be32(const uint8_t *p) {
    return ((uint32_t)p[0]<<24) | ((uint32_t)p[1]<<16) |
           ((uint32_t)p[2]<<8) | p[3];
}
