#include <Headers/kern_api.hpp>
#include <Headers/plugin_start.hpp>
#include <libkern/libkern.h>

#include "FramebufferLayout.hpp"

// v1.2 = v1.0 (watermark guard + native panel clock fallback)
//      + configureColorPipeLine route: clear FB+0x4248 bit 10 before the
//        original runs.  Bit 10 gates AppleIntelDisplayPath::configurePipeHDRMode
//        (verified in the Tahoe 26.7.1 framebuffer, btl $0xa at configureColorPipeLine).
//        The panel EDID carries HDR static metadata, so the native driver enables
//        pipe HDR mode while the surface is 8-bit SDR -> color cast / lost red.
//        This mirrors the K3502ZA daily NootedGreen build (Gen11::configureColorPipeLine).
//        The 16X NootedGreen contains the same wrapper but never routes it (dead code).

namespace {
constexpr size_t WatermarkOffset = 0x7326b;
constexpr size_t CleanupOffset = 0x732c5;
constexpr size_t ClockOffset = 0x6d0fc;
constexpr uint64_t PanelClockHz = 586800000;
constexpr uint64_t MinimumWatermarkClockHz = 1000000;

const char *paths[] = {
    "/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer",
};
KernelPatcher::KextInfo framebuffer {
    "com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer", paths, 1,
    {false, false, false, true}, {}, KernelPatcher::KextInfo::Unloaded
};

const char *clockSymbol =
    "__ZN24AppleIntelBaseController29adjustPixelClockForWatermarksEP21AppleIntelFramebufferP21AppleIntelDisplayPathbP10CRTCParams";
using ClockFunction = uint64_t (*)(void *, void *, void *, bool, void *);
ClockFunction originalClock {};

const char *colorSymbol =
    "__ZN15AppleIntelPlane22configureColorPipeLineEP19FlipTransactionArgsb";
using ColorPipeFunction = void (*)(void *, void *, bool);
ColorPipeFunction originalColorPipe {};

template <typename T>
T field(const void *object, size_t offset) {
    T result;
    memcpy(&result, static_cast<const uint8_t *>(object) + offset, sizeof(T));
    return result;
}

uint64_t adjustClock(void *controller, void *fb, void *path, bool forWatermarks, void *params) {
    const uint64_t adjusted = originalClock(controller, fb, path, forWatermarks, params);
    if (!forWatermarks || adjusted >= MinimumWatermarkClockHz || !fb || !path)
        return adjusted;

    // Both native 2880x1620 EDID modes (60 and 120 Hz) use this pixel clock.
    // Do not substitute it for external, scaled, or doubled-clock modes.
    if (field<uint32_t>(fb, 0x1dc) != 0 || field<uint8_t>(fb, 0x425c) != 0 ||
        field<uint32_t>(path, 0xf8) != 2880 || field<uint32_t>(path, 0xfc) != 1620)
        return adjusted;

    SYSLOG("panelwm", "FB0 native watermark clock restored to %llu Hz",
           static_cast<unsigned long long>(PanelClockHz));
    return PanelClockHz;
}

void colorPipeWrapper(void *plane, void *flipArgs, bool param2) {
    // AppleIntelPlane::configureColorPipeLine clears nothing by itself; the native
    // driver enables configurePipeHDRMode when FB+0x4248 bit 10 is set.
    if (plane) {
        void *fb = *reinterpret_cast<void **>(reinterpret_cast<uint8_t *>(plane) + 0x68);
        if (fb) {
            auto *mask = reinterpret_cast<uint32_t *>(reinterpret_cast<uint8_t *>(fb) + 0x4248);
            *mask &= ~(1u << 10);
        }
    }
    if (originalColorPipe)
        originalColorPipe(plane, flipArgs, param2);
}

void patchFramebuffer(void *, KernelPatcher &patcher, size_t index,
                      mach_vm_address_t address, size_t size) {
    if (index != framebuffer.loadIndex)
        return;

    using namespace FramebufferLayout;
    static_assert(sizeof(Original) == sizeof(Guard), "in-place patch");
    auto *image = reinterpret_cast<uint8_t *>(address);
    if (size < CleanupOffset + sizeof(Cleanup) ||
        memcmp(image + UuidOffset, UuidCommand, sizeof(UuidCommand)) ||
        memcmp(image + WatermarkOffset, Original, sizeof(Original)) ||
        memcmp(image + CleanupOffset, Cleanup, sizeof(Cleanup))) {
        SYSLOG("panelwm", "framebuffer layout mismatch");
        return;
    }

    if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
        SYSLOG("panelwm", "could not open framebuffer write window");
        return;
    }
    memcpy(image + WatermarkOffset, Guard, sizeof(Guard));
    auto restored = MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
    PANIC_COND(restored != KERN_SUCCESS, "panelwm", "could not restore kernel write protection");

    const auto clock = patcher.solveSymbol(index, clockSymbol, address, size);
    bool clockInstalled = false;
    if (clock == address + ClockOffset &&
        !memcmp(image + ClockOffset, ClockPrologue, sizeof(ClockPrologue))) {
        KernelPatcher::RouteRequest routes[] {
            {clockSymbol, adjustClock, originalClock}
        };
        clockInstalled = patcher.routeMultiple(index, routes, address, size);
    }

    const auto color = patcher.solveSymbol(index, colorSymbol, address, size);
    bool colorInstalled = false;
    if (color && color >= address && color - address <= size - 8) {
        KernelPatcher::RouteRequest routes[] {
            {colorSymbol, colorPipeWrapper, originalColorPipe}
        };
        colorInstalled = patcher.routeMultiple(index, routes, address, size);
    }
    if (auto *root = IORegistryEntry::getRegistryRoot()) {
        root->setProperty("K3502ZA-WatermarkFix", clockInstalled ? "guard-and-panel-clock" : "guard-only");
        root->setProperty("K3502ZA-HDRFix", colorInstalled ? "armed" : "route-failed");
    }
    SYSLOG("panelwm", "watermark guard installed, native clock fallback %s, HDR pipe fix %s",
           clockInstalled ? "installed" : "unavailable",
           colorInstalled ? "armed" : "route-failed");
}

const char *disable = "-k3502wmoff";
}

PluginConfiguration ADDPR(config) {
    xStringify(PRODUCT_NAME),
    parseModuleVersion(xStringify(MODULE_VERSION)),
    LiluAPI::AllowNormal,
    &disable, 1,
    nullptr, 0,
    nullptr, 0,
    KernelVersion::Tahoe, KernelVersion::Tahoe,
    [] {
        auto error = lilu.onKextLoad(&framebuffer, 1, patchFramebuffer);
        if (error != LiluAPI::Error::NoError)
            SYSLOG("panelwm", "could not register framebuffer callback: %d", static_cast<int>(error));
    }
};
