#pragma once

#include <stdint.h>

namespace ASUSBootDmcPolicy {
// Intel Display 13 (ADL-P) Main DMC and Pipe A DMC event handler blocks.
// Linux i915 intel_dmc_regs.h: DMC_EVENT_HANDLER_COUNT_GEN12 = 8.
constexpr uint32_t EventHandlerCount = 8;
constexpr uint32_t MainEvtHtpBase = 0x8F004U;
constexpr uint32_t MainEvtCtlBase = 0x8F034U;
constexpr uint32_t PipeAEvtHtpBase = 0x5F004U;
constexpr uint32_t PipeAEvtCtlBase = 0x5F034U;

// Linux i915 dmc_evt_ctl_disable():
//   DMC_EVT_CTL_TYPE_EDGE_0_1 (3 << 16) | DMC_EVT_CTL_EVENT_ID_FALSE (1 << 8)
//   Bit 31 (ENABLE) = 0, Bit 30 (RECURRING) = 0.
constexpr uint32_t EvtCtlDisable = (3U << 16) | (1U << 8);
constexpr uint32_t EvtHtpDisable = 0U;

// HSW_PWR_WELL_CTL2 (0x45404) bit 10 = ADL-P PW_A hardware state bit.
constexpr uint32_t PwAStateBit = 1U << 10;

constexpr uint32_t mainEvtCtl(uint32_t slot) {
    return MainEvtCtlBase + slot * 4U;
}

constexpr uint32_t mainEvtHtp(uint32_t slot) {
    return MainEvtHtpBase + slot * 4U;
}

constexpr uint32_t pipeAEvtCtl(uint32_t slot) {
    return PipeAEvtCtlBase + slot * 4U;
}

constexpr uint32_t pipeAEvtHtp(uint32_t slot) {
    return PipeAEvtHtpBase + slot * 4U;
}

constexpr bool pipeAPowerWellReady(uint32_t pwDriverValue) {
    return pwDriverValue != UINT32_MAX && (pwDriverValue & PwAStateBit) != 0;
}

template <typename Writer>
inline void disableEventHandlers(Writer &&writeReg32, bool includePipeA) {
    for (uint32_t slot = 0; slot < EventHandlerCount; ++slot) {
        writeReg32(mainEvtCtl(slot), EvtCtlDisable);
        writeReg32(mainEvtHtp(slot), EvtHtpDisable);
    }
    if (includePipeA) {
        for (uint32_t slot = 0; slot < EventHandlerCount; ++slot) {
            writeReg32(pipeAEvtCtl(slot), EvtCtlDisable);
            writeReg32(pipeAEvtHtp(slot), EvtHtpDisable);
        }
    }
}
}
