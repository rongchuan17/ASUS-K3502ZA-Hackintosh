#pragma once

#include <stdint.h>

namespace ASUSBootDomainPolicy {
constexpr uint32_t PipeEnable = 1U << 31;

constexpr bool pipeEnabled(uint32_t value) {
    return value != UINT32_MAX && (value & PipeEnable);
}

constexpr bool pipeDisabled(uint32_t value) {
    return value != UINT32_MAX && !(value & PipeEnable);
}

constexpr bool lostPipeOnFailedAux(bool sawEnabledPipe, bool failed, uint32_t before, uint32_t after) {
    return failed && (sawEnabledPipe || pipeEnabled(before)) &&
        (pipeDisabled(before) || pipeDisabled(after));
}
}
