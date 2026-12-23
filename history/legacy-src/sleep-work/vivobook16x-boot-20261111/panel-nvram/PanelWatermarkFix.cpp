#include <Headers/kern_api.hpp>
#include <Headers/plugin_start.hpp>
#include <libkern/libkern.h>
#include <IOKit/pci/IOPCIDevice.h>
#include <IOKit/IORegistryEntry.h>
#include <kern/clock.h>
#include <kern/thread_call.h>

#include "FramebufferLayout.hpp"
#include "SavedDisplayConfig.hpp"
#include "../../../src/NootedGreen-pm-repair/ASUSFbtDividePlan.hpp"

namespace {
constexpr size_t WatermarkOffset = 0x7326b;
constexpr size_t CleanupOffset = 0x732c5;
constexpr size_t ClockOffset = 0x6d0fc;
constexpr size_t OutputCscOffset = 0xeccb4;
constexpr uint8_t OutputCscPrologue[] = {
    0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54,
    0x53, 0x48, 0x83, 0xec, 0x78
};
constexpr const char *OutputCscSymbol =
    "__ZN21AppleIntelDisplayPath17configurePipeOCSCEP19FlipTransactionArgs10IGColorCtl";
constexpr size_t HdrOffset = 0x704d;
constexpr uint8_t HdrOriginal[] = {0x0f, 0xba, 0xe3, 0x0a, 0x73, 0x44};
// Clear HDR from the local feature mask and take the existing non-HDR path.
constexpr uint8_t HdrSdr[] = {0x80, 0xe7, 0xfb, 0x90, 0xeb, 0x44};
constexpr uint64_t PanelClockHz = 586800000;
constexpr uint64_t MinimumWatermarkClockHz = 1000000;

// Intel display pipe CSC and DP transcoder registers, in BAR0.
constexpr uint32_t PipeCscOffsets[] = {
    0x28, 0x10, 0x14, 0x18, 0x1c, 0x20, 0x24, 0x40, 0x44, 0x48,
    0x50, 0x54, 0x58, 0x5c, 0x60, 0x64, 0x74, 0x78, 0x7c
};
constexpr uint32_t TranscoderBases[] = {0x60400, 0x61400, 0x62400, 0x63400, 0x6f400};
constexpr uint32_t DisplayPowerStatus = 0x45400;
constexpr uint32_t LastRegister = 0x6f410;
constexpr uint32_t DelayMilliseconds = 90000;
thread_call_t colorProbeCall {};

bool captureColorRegisters(IOPCIDevice *gpu, IORegistryEntry *root) {
    auto *mapping = gpu->mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress0, kIOMapReadOnly);
    if (!mapping)
        return false;
    const bool mapped = mapping->getVirtualAddress() &&
                        mapping->getLength() >= LastRegister + sizeof(uint32_t);
    if (mapped) {
        auto *mmio = reinterpret_cast<const volatile uint32_t *>(mapping->getVirtualAddress());
        struct RegisterValue {
            uint32_t offset;
            uint32_t value;
        };
        RegisterValue snapshot[1 + 4 * (arrsize(PipeCscOffsets) + 1) + arrsize(TranscoderBases) * 2];
        size_t count = 0;
        auto sample = [&](uint32_t offset) {
            snapshot[count++] = {offset, mmio[offset / sizeof(uint32_t)]};
        };
        sample(DisplayPowerStatus);
        for (uint32_t pipe = 0; pipe < 4; ++pipe) {
            for (uint32_t offset : PipeCscOffsets)
                sample(0x49000 + pipe * 0x100 + offset);
            sample(0x4a480 + pipe * 0x800);
        }
        for (uint32_t base : TranscoderBases) {
            sample(base);
            sample(base + 0x10);
        }
        root->setProperty("K3502ZA-ColorRegisters", snapshot, sizeof(snapshot));
    }
    mapping->release();
    return mapped;
}

void captureColorProbe(thread_call_param_t, thread_call_param_t) {
    auto *root = IORegistryEntry::getRegistryRoot();
    if (!root)
        return;
    auto *iterator = IORegistryIterator::iterateOver(gIOServicePlane, kIORegistryIterateRecursively);
    if (!iterator) {
        root->setProperty("K3502ZA-ColorProbe", "iterator-unavailable");
        return;
    }
    const char *status = "gpu-unavailable";
    while (auto *entry = iterator->getNextObject()) {
        auto *gpu = OSDynamicCast(IOPCIDevice, entry);
        if (!gpu || strcmp(gpu->getName(), "IGPU"))
            continue;
        const auto *path = OSDynamicCast(OSString, gpu->getProperty("acpi-path"));
        if (!path || !path->isEqualTo("IOACPIPlane:/_SB/PC00@0/GFX0@20000"))
            continue;
        if (!(gpu->configRead16(static_cast<UInt8>(kIOPCIConfigCommand)) & kIOPCICommandMemorySpace)) {
            status = "memory-decoding-disabled";
            break;
        }
        status = captureColorRegisters(gpu, root) ? "captured" : "bar-unavailable";
        break;
    }
    iterator->release();
    root->setProperty("K3502ZA-ColorProbe", status);
}

void scheduleColorProbe(IORegistryEntry *root) {
    colorProbeCall = thread_call_allocate(captureColorProbe, nullptr);
    if (!colorProbeCall) {
        root->setProperty("K3502ZA-ColorProbe", "allocation-failed");
        return;
    }
    uint64_t deadline {};
    clock_interval_to_deadline(DelayMilliseconds, NSEC_PER_MSEC, &deadline);
    root->setProperty("K3502ZA-ColorProbe", "scheduled");
    thread_call_enter_delayed(colorProbeCall, deadline);
}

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
using OutputCscFunction = void (*)(void *, void *, uint32_t);
OutputCscFunction originalOutputCsc {};
bool forceRgb {};

template <typename T>
T field(const void *object, size_t offset) {
    T result;
    memcpy(&result, static_cast<const uint8_t *>(object) + offset, sizeof(T));
    return result;
}

void configureOutputCsc(void *path, void *flip, uint32_t control) {
    constexpr uint32_t DisableOutputCsc = 1;
    constexpr uint32_t EnableOutputCsc = 2;
    constexpr uint32_t UpdateOutputCsc = 4;
    constexpr uint32_t PipeACscMode = 0x49028;
    constexpr uint32_t PipeAOutputCscCoefficients = 0x49050;
    constexpr uint8_t Bt709OutputMode = 9;

    // Match the internal panel's native timing and the observed pipe and matrix.
    if ((control & (EnableOutputCsc | UpdateOutputCsc)) &&
        field<uint32_t>(path, 0x38) == PipeACscMode &&
        field<uint32_t>(path, 0x48) == PipeAOutputCscCoefficients &&
        field<uint32_t>(path, 0xf8) == 2880 && field<uint32_t>(path, 0xfc) == 1620) {
        const auto *colorOwner = field<void *>(path, 0x32b0);
        if (colorOwner && field<uint8_t>(colorOwner, 0x4233) == Bt709OutputMode) {
            // Use the driver's existing disable branch and its normal flip packet.
            control = (control & ~(EnableOutputCsc | UpdateOutputCsc)) | DisableOutputCsc;
        }
    }
    originalOutputCsc(path, flip, control);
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
    // Guard the separate timing-read division while preserving the native zero-output and unlock path.
    const bool timingInstalled = ASUSFbtDivide::commit(image, size);
    const bool hdrInstalled = !memcmp(image + HdrOffset, HdrOriginal, sizeof(HdrOriginal));
    if (hdrInstalled)
        memcpy(image + HdrOffset, HdrSdr, sizeof(HdrSdr));
    const bool nvramInstalled = SavedDisplayConfig::install(image, size);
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
    bool outputCscInstalled = false;
    if (forceRgb) {
        const auto outputCsc = patcher.solveSymbol(index, OutputCscSymbol, address, size);
        if (size >= OutputCscOffset + sizeof(OutputCscPrologue) &&
            outputCsc == address + OutputCscOffset &&
            !memcmp(image + OutputCscOffset, OutputCscPrologue, sizeof(OutputCscPrologue))) {
            KernelPatcher::RouteRequest routes[] {
                {OutputCscSymbol, configureOutputCsc, originalOutputCsc}
            };
            outputCscInstalled = patcher.routeMultiple(index, routes, address, size);
        }
    }
    if (auto *root = IORegistryEntry::getRegistryRoot()) {
        root->setProperty("K3502ZA-WatermarkFix", clockInstalled ? "guard-and-panel-clock" : "guard-only");
        root->setProperty("K3502ZA-HDRFix", hdrInstalled ? "inline-sdr" : "signature-mismatch");
        root->setProperty("K3502ZA-TimingDivide", timingInstalled ? "applied" : "signature-mismatch");
        root->setProperty("K3502ZA-OutputCSC",
                          outputCscInstalled ? "native-rgb-route" :
                          forceRgb ? "route-unavailable" : "disabled");
        root->setProperty("K3502ZA-NVRAMFix", nvramInstalled ? "saved-config-writer" : "unavailable");
        scheduleColorProbe(root);
    }
    SYSLOG("panelwm", "timing-read divide guard %s", timingInstalled ? "installed" : "unavailable");
    SYSLOG("panelwm", "watermark guard installed, native clock fallback %s",
           clockInstalled ? "installed" : "unavailable");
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
        forceRgb = !checkKernelArgument("-k3502ocsc-off");
        if (!checkKernelArgument("-k3502nvram-off"))
            SavedDisplayConfig::writeLock = IOLockAlloc();
        auto error = lilu.onKextLoad(&framebuffer, 1, patchFramebuffer);
        if (error != LiluAPI::Error::NoError)
            SYSLOG("panelwm", "could not register framebuffer callback: %d", static_cast<int>(error));
    }
};
