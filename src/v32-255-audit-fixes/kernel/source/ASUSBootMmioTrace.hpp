#pragma once

#include <stdint.h>

class NGreen;

namespace ASUSBootMmioTrace {
enum class Source : uint32_t { Register = 1, Fast, Direct, PointerForward };

extern bool active;

inline bool isActive() {
    return __atomic_load_n(&active, __ATOMIC_ACQUIRE);
}

bool watched(unsigned long reg);
int begin(NGreen *gpu, unsigned long reg, Source source, uintptr_t caller,
          uint32_t requested, uint32_t effective);
void finish(NGreen *gpu, int slot);
}
