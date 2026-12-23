#ifndef ASUS_PANEL_POLICY_HPP
#define ASUS_PANEL_POLICY_HPP

#include <stdint.h>

// SDC416E / ATNA56AC01-0: EDID base DTDs and active Windows modes agree.
// Valid 256-byte EDID SHA256:
// 024698fece0bd6e612b345d6c41fddcff34d632f0a0f78c7d1a509422abe6c3a
namespace ASUSPanelPolicy {
constexpr uint32_t NativeWidth = 2880;
constexpr uint32_t NativeHeight = 1620;
constexpr uint64_t MinClockHz = 1000000ULL;
constexpr uint64_t MaxClockHz = 2000000000ULL;
constexpr uint64_t PanelClockHz = 586800000ULL;

template <typename Timing>
bool matchesPanelGeometry(const Timing &t) {
    // The panel's 60 Hz mode uses the same pixel clock and a longer VBLANK.
    // Matching all of these fields avoids guessing from resolution alone.
    return t.horizontalActive == NativeWidth && t.verticalActive == NativeHeight &&
        t.horizontalBlanking == 80 && t.horizontalSyncOffset == 8 &&
        t.horizontalSyncPulseWidth == 32 &&
        (t.verticalBlanking == 32 || t.verticalBlanking == 1684) &&
        t.verticalSyncOffset == 16 && t.verticalSyncPulseWidth == 8;
}

template <typename Timing>
bool recoverPixelClock(Timing &t) {
    if (t.pixelClock >= MinClockHz || !matchesPanelGeometry(t)) return false;
    t.pixelClock = PanelClockHz;
    return true;
}

template <typename Timing>
bool pathClockNeedsRepair(const Timing &t, uint64_t pathClock) {
    return pathClock < MinClockHz && t.pixelClock == PanelClockHz && matchesPanelGeometry(t);
}

template <typename Timing>
uint64_t refreshMilliHz(const Timing &t) {
    if (t.pixelClock < MinClockHz || t.pixelClock > MaxClockHz)
        return 0;
    const uint64_t htotal = uint64_t(t.horizontalActive) + t.horizontalBlanking;
    const uint64_t vtotal = uint64_t(t.verticalActive) + t.verticalBlanking;
    if (!htotal || !vtotal || htotal > 65535 || vtotal > 65535)
        return 0;
    return uint64_t(t.pixelClock) * 1000ULL / (htotal * vtotal);
}

template <typename Timing>
bool usable(const Timing &t, bool nativeOnly = false) {
    if (!t.horizontalActive || !t.verticalActive ||
        t.horizontalActive > NativeWidth || t.verticalActive > NativeHeight)
        return false;
    if (nativeOnly && (t.horizontalActive != NativeWidth ||
                       t.verticalActive != NativeHeight))
        return false;
    if (!t.horizontalBlanking || !t.verticalBlanking ||
        !t.horizontalSyncPulseWidth || !t.verticalSyncPulseWidth)
        return false;
    if (uint64_t(t.horizontalSyncOffset) + t.horizontalSyncPulseWidth > t.horizontalBlanking ||
        uint64_t(t.verticalSyncOffset) + t.verticalSyncPulseWidth > t.verticalBlanking)
        return false;
    const uint64_t refresh = refreshMilliHz(t);
    // Small tolerance around nominal 120 Hz; lower valid EDID modes remain usable.
    return refresh >= 20000 && refresh <= 121000;
}
} // namespace ASUSPanelPolicy

#endif
