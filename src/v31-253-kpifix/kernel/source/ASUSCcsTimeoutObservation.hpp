#ifndef ASUS_CCS_TIMEOUT_OBSERVATION_HPP
#define ASUS_CCS_TIMEOUT_OBSERVATION_HPP
#include <stdint.h>
// Only the preexisting serialized timeout owner calls observe. Readers consume
// the sticky masks only. The same pair does not establish queue identity.
namespace ASUSCcsTimeoutObservation {
struct Last {
    uint64_t machine;
    uint32_t sent, done;
};
struct State {
    Last slot[8];
    uint32_t seen, repeated, empty, invalid;
};
static inline void mark(uint32_t &value, uint32_t bit) {
    __atomic_fetch_or(&value, bit, __ATOMIC_RELAXED);
}
template<class Record> static inline void observe(State &s, const Record &r) {
    if (r.index < 24 || r.index > 31) return;
    const uint32_t ch = r.index - 24, bit = 1u << ch;
    const auto &a = r.before;
    const auto &b = r.after;
    auto &last = s.slot[ch];
    if (!a.machine || a.machine != b.machine || (a.valid & b.valid & 12u) != 12u) {
        last = {}; mark(s.invalid,bit); return;
    }
    const uint32_t gap = b.submitted - b.returned;
    if (r.result || !gap || gap >= 0x80000000u ||
        a.submitted != b.submitted || a.returned != b.returned) {
        last = {}; return;
    }
    mark(s.seen,bit);
    if (last.machine == b.machine && last.sent == b.submitted && last.done == b.returned)
        mark(s.repeated,bit);
    if (r.activeCalls == 1 && (r.active.valid & 1u) &&
        r.active.scheduler && r.active.scheduler == a.scheduler &&
        !r.active.first.object && !r.active.second.object)
        mark(s.empty,bit);
    last = {b.machine,b.submitted,b.returned};
}
}
#endif
