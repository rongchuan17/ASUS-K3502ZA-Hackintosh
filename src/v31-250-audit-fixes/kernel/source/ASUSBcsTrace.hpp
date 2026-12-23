#ifndef ASUS_BCS_TRACE_HPP
#define ASUS_BCS_TRACE_HPP
#include <stdint.h>

// 只记录首次事件，不循环覆盖；写入路径不分配内存、不读写硬件。
namespace ASUSBcsTrace {
struct Event {
    uint32_t begin, event;
    uint64_t uptimeNs;
    uint32_t kind, index, tail, value, end, reserved;
};
static_assert(sizeof(Event) == 40, "BCS trace event ABI");
template <unsigned Capacity> struct Buffer {
    uint32_t magic = 0x31534342, version = 1, capacity = Capacity, next = 0;
    uint32_t recordBytes = sizeof(Event), reserved[3] = {};
    Event events[Capacity] = {};
    bool full() const { return __atomic_load_n(&next, __ATOMIC_RELAXED) >= Capacity; }
    void append(uint32_t event, uint64_t now, uint32_t kind = 0,
                uint32_t index = 0, uint32_t tail = 0, uint32_t value = 0) {
        if (__atomic_load_n(&next, __ATOMIC_RELAXED) >= Capacity) return;
        uint32_t slot = __atomic_fetch_add(&next, 1, __ATOMIC_RELAXED);
        if (slot >= Capacity) return;
        auto &r = events[slot];
        r.begin = slot + 1; r.event = event; r.uptimeNs = now;
        r.kind = kind; r.index = index; r.tail = tail; r.value = value;
        __atomic_store_n(&r.end, slot + 1, __ATOMIC_RELEASE);
    }
};
static_assert(sizeof(Buffer<64>) == 2592, "BCS lifecycle ABI");
}
#endif
