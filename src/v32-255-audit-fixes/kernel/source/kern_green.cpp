//  Copyright © 2026 Stezza @ inc. Licensed under the Thou Shalt Not Profit License version 1.0. See LICENSE for
//  details.

#include "kern_green.hpp"
#include "kern_gen11.hpp"
#include "kern_genx.hpp"
#include "kern_model.hpp"
#include "ASUSBootWaitForStampPolicy.hpp"
#include "ASUSConsoleShutdown.hpp"
#include "ASUSOrphanPoolCapPolicy.hpp"
#include "ASUSPciConfigPolicy.hpp"
#include "DYLDPatches.hpp"
#include "HDMI.hpp"
#include "kern_patcherplus.hpp"
#include <Headers/kern_api.hpp>
#include <Headers/kern_devinfo.hpp>
#include <IOKit/IOMemoryDescriptor.h>
#include <pexpert/pexpert.h>


static const char *pathIOAcceleratorFamily2= "/System/Library/Extensions/IOAcceleratorFamily2.kext/Contents/MacOS/IOAcceleratorFamily2";
static const char *pathAGDP = "/System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/"
							  "AppleGraphicsDevicePolicy.kext/Contents/MacOS/AppleGraphicsDevicePolicy";
static const char *pathBacklight = "/System/Library/Extensions/AppleBacklight.kext/Contents/MacOS/AppleBacklight";
static const char *pathMCCSControl = "/System/Library/Extensions/AppleMCCSControl.kext/Contents/MacOS/AppleMCCSControl";
static const char *pathIOGraphics= "/System/Library/Extensions/IOGraphicsFamily.kext/IOGraphicsFamily";

static const char *pathACPIPlatform = "/System/Library/Extensions/AppleACPIPlatform.kext/Contents/MacOS/AppleACPIPlatform";
static KernelPatcher::KextInfo kextACPIPlatform {"com.apple.driver.AppleACPIPlatform", &pathACPIPlatform, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded};

static KernelPatcher::KextInfo kextAGDP {"com.apple.driver.AppleGraphicsDevicePolicy", &pathAGDP, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded};
static KernelPatcher::KextInfo kextBacklight {"com.apple.driver.AppleBacklight", &pathBacklight, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded};
static KernelPatcher::KextInfo kextMCCSControl {"com.apple.driver.AppleMCCSControl", &pathMCCSControl, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded};
static KernelPatcher::KextInfo kextIOGraphics { "com.apple.iokit.IOGraphicsFamily", &pathIOGraphics, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded };

static mach_vm_address_t gAsusConsoleOriginal = 0;
static mach_vm_address_t gAsusShutdownMarkerOriginal = 0;
static bool (*gAsusFramebufferFillBlack)(void *) = nullptr;
static int (*gAsusInUserspaceReboot)() = nullptr;
static uint64_t gAsusConsoleShutdownDeadline = 0;
static void *gAsusConsoleFramebuffer = nullptr;
static bool gAsusIOGraphicsUUIDVerified = false;
static bool gAsusShutdownMarkerAttempted = false;
static bool gAsusShutdownMarkerArmed = false;
static bool gAsusConsoleOutputCscLatched = false;
static bool gAsusConsoleOutputCscHeldLogged = false;

static bool asusConsoleFixDisabled() {
	return checkKernelArgument("-ngreennoshutdownconsolefix");
}

static bool asusConsoleFillEnabled() {
	return !asusConsoleFixDisabled() && !checkKernelArgument("-ngreennoconsolefill");
}

static bool asusConsoleCscEnabled() {
	return !asusConsoleFixDisabled() && !checkKernelArgument("-ngreennoconsolecsc");
}

static void asusConsoleMarkShutdown() {
	if (gAsusShutdownMarkerOriginal)
		FunctionCast(asusConsoleMarkShutdown, gAsusShutdownMarkerOriginal)();
	uint64_t deadline = 0;
	clock_interval_to_deadline(15, kSecondScale, &deadline);
	uint64_t expected = 0;
	__atomic_compare_exchange_n(&gAsusConsoleShutdownDeadline, &expected, deadline, false,
	                            __ATOMIC_RELEASE, __ATOMIC_RELAXED);
}

bool ASUSConsoleShutdown::shutdownCommittedAndActive() {
	const auto deadline = __atomic_load_n(&gAsusConsoleShutdownDeadline, __ATOMIC_ACQUIRE);
	return deadline != 0 && mach_absolute_time() <= deadline &&
	       gAsusInUserspaceReboot && !gAsusInUserspaceReboot();
}

bool ASUSConsoleShutdown::outputCscLatched() {
	return __atomic_load_n(&gAsusConsoleOutputCscLatched, __ATOMIC_ACQUIRE);
}

void ASUSConsoleShutdown::markOutputCscLatched() {
	__atomic_store_n(&gAsusConsoleOutputCscLatched, true, __ATOMIC_RELEASE);
}

uint32_t ASUSConsoleShutdown::filterPipeAOutputCscWrite(unsigned long reg, uint32_t val) {
	if (!isOutputCscReg(reg) || !outputCscLatched() || !asusConsoleCscEnabled() ||
	    !shutdownCommittedAndActive())
		return val;
	const uint32_t filtered = filterOutputCscWrite(reg, val, true);
	if (filtered != val) {
		bool expected = false;
		if (__atomic_compare_exchange_n(&gAsusConsoleOutputCscHeldLogged, &expected, true, false,
		                                __ATOMIC_ACQ_REL, __ATOMIC_RELAXED)) {
			IOLog("ASUS-CONSOLE-BLACK: held reg=0x%x 0x%x -> 0x%x\n",
			      static_cast<unsigned>(reg & 0xfffffu), val, filtered);
		}
	}
	return filtered;
}

static void asusFillFramebufferFull(void *framebuffer) {
	if (!framebuffer || !gAsusFramebufferFillBlack || !gAsusIOGraphicsUUIDVerified)
		return;
	if (!gAsusFramebufferFillBlack(framebuffer))
		return;
	// Clear 256-byte row-tail padding (e.g. 11776 - 11520) within the verified fVramMap
	// length so X-tiled scanout also reads pure black RGB(0,0,0) across every tile.
	const auto *fbBytes = static_cast<const uint8_t *>(framebuffer);
	auto *vramBase = *reinterpret_cast<uint8_t *const *>(fbBytes + ASUSConsoleShutdown::OffsetVramBase);
	const uint32_t rowBytes = *reinterpret_cast<const uint32_t *>(fbBytes + ASUSConsoleShutdown::OffsetRowBytes);
	auto *vramMap = *reinterpret_cast<IOMemoryMap *const *>(fbBytes + ASUSConsoleShutdown::OffsetVramMap);
	const auto *priv = *reinterpret_cast<const uint8_t *const *>(fbBytes + ASUSConsoleShutdown::OffsetPriv);
	if (!vramBase || !vramMap || !priv)
		return;
	const uint32_t bpp = *reinterpret_cast<const uint32_t *>(priv + ASUSConsoleShutdown::OffsetPrivBpp);
	const uint32_t width = *reinterpret_cast<const uint32_t *>(priv + ASUSConsoleShutdown::OffsetPrivWidth);
	const uint32_t height = *reinterpret_cast<const uint32_t *>(priv + ASUSConsoleShutdown::OffsetPrivHeight);
	size_t activeRowBytes = 0, tailBytes = 0;
	if (ASUSConsoleShutdown::canZeroRowTails(width, height, bpp, rowBytes,
	                                         static_cast<size_t>(vramMap->getLength()),
	                                         activeRowBytes, tailBytes)) {
		ASUSConsoleShutdown::zeroRowTails(vramBase, height, rowBytes, activeRowBytes, tailBytes);
	}
}

void ASUSConsoleShutdown::noteConsoleModeAndBlackout(void *framebuffer, bool beforeModeset) {
	if (!framebuffer || !shutdownCommittedAndActive())
		return;
	__atomic_store_n(&gAsusConsoleFramebuffer, framebuffer, __ATOMIC_RELEASE);
	if (!beforeModeset && asusConsoleFillEnabled())
		asusFillFramebufferFull(framebuffer);
	if (asusConsoleCscEnabled())
		applyPipeAOutputCscBlackIfActive(beforeModeset ? "pre-modeset" : "post-modeset");
}

void ASUSConsoleShutdown::noteWsaaAttributeExit(void *framebuffer) {
	if (!framebuffer || !outputCscLatched() || !asusConsoleCscEnabled() ||
	    !shutdownCommittedAndActive())
		return;
	if (framebuffer != __atomic_load_n(&gAsusConsoleFramebuffer, __ATOMIC_ACQUIRE))
		return;
	applyPipeAOutputCscBlackIfActive("post-wsrv");
}

static void asusSetPlatformConsole(void *framebuffer, PE_Video *info,
                                   unsigned int operation, unsigned long long caller) {
	const bool hasInfo = (info != nullptr);
	const bool infoValid = hasInfo && ASUSConsoleShutdown::expectedConsoleInfo(
	    info->v_width, info->v_height, info->v_depth, info->v_rowBytes, info->v_baseAddr);
	const bool fbMatches = framebuffer != nullptr &&
	    framebuffer == __atomic_load_n(&gAsusConsoleFramebuffer, __ATOMIC_ACQUIRE);
	const bool trigger = ASUSConsoleShutdown::shouldTriggerOnConsoleOp(
	    operation, kPEEnableScreen, hasInfo, infoValid, fbMatches,
	    ASUSConsoleShutdown::shutdownCommittedAndActive());
	if (trigger && asusConsoleFillEnabled())
		asusFillFramebufferFull(framebuffer);
	FunctionCast(asusSetPlatformConsole, gAsusConsoleOriginal)(framebuffer, info, operation, caller);
	if (trigger && asusConsoleCscEnabled())
		ASUSConsoleShutdown::applyPipeAOutputCscBlackIfActive("enable-screen");
}

static void armAsusShutdownMarker(KernelPatcher &patcher) {
	if (gAsusShutdownMarkerAttempted)
		return;
	gAsusShutdownMarkerAttempted = true;
	const bool wantAny = asusConsoleFillEnabled() || asusConsoleCscEnabled();
	const char *markerStatus = "disabled";
	const char *cscStatus = "disabled";
	if (wantAny) {
		gAsusInUserspaceReboot = reinterpret_cast<int (*)()>(
		    patcher.solveSymbol(KernelPatcher::KernelID, "_get_system_inuserspacereboot"));
		patcher.clearError();
		if (gAsusInUserspaceReboot) {
			KernelPatcher::RouteRequest marker {
				"__ZN6OSKext12willShutdownEv",
				asusConsoleMarkShutdown,
				gAsusShutdownMarkerOriginal
			};
			if (patcher.routeMultipleLong(KernelPatcher::KernelID, &marker, 1) &&
			    gAsusShutdownMarkerOriginal) {
				gAsusShutdownMarkerArmed = true;
				markerStatus = "armed";
			} else {
				patcher.clearError();
				markerStatus = "route-failed";
			}
		} else {
			markerStatus = "symbol-missing";
		}
		if (asusConsoleCscEnabled())
			cscStatus = gAsusShutdownMarkerArmed ? "armed-v2-csc-hold" : "marker-unavailable";
	}
	if (auto *root = IORegistryEntry::getRegistryRoot()) {
		root->setProperty("asus-console-shutdown-marker", markerStatus);
		root->setProperty("asus-console-output-black", cscStatus);
		if (!asusConsoleFillEnabled())
			root->setProperty("asus-console-native-fill", "disabled");
	}
}

static void installAsusConsoleFill(KernelPatcher &patcher, size_t index,
                                   mach_vm_address_t address, size_t size) {
	armAsusShutdownMarker(patcher);
	const char *status = "disabled";
	if (asusConsoleFillEnabled() || asusConsoleCscEnabled()) {
		if (!gAsusShutdownMarkerArmed) {
			status = "marker-unavailable";
		} else if (!ASUSConsoleShutdown::matchIOGraphicsUUID(
		               reinterpret_cast<const uint8_t *>(address), size)) {
			status = "uuid-mismatch";
		} else {
			gAsusIOGraphicsUUIDVerified = true;
			gAsusFramebufferFillBlack = reinterpret_cast<bool (*)(void *)>(
			    patcher.solveSymbol(index, "__ZN13IOFramebuffer20fillFramebufferBlackEv", address, size));
			patcher.clearError();
			if (!gAsusFramebufferFillBlack && asusConsoleFillEnabled()) {
				status = "symbol-missing";
			} else {
				KernelPatcher::RouteRequest console {
					"__ZN13IOFramebuffer18setPlatformConsoleEP8PE_Videojy",
					asusSetPlatformConsole,
					gAsusConsoleOriginal
				};
				if (patcher.routeMultiple(index, &console, 1, address, size) && gAsusConsoleOriginal) {
					status = asusConsoleFillEnabled() ? "armed" : "csc-hook-only";
				} else {
					patcher.clearError();
					status = "route-failed";
				}
			}
		}
	}
	if (auto *root = IORegistryEntry::getRegistryRoot())
		root->setProperty("asus-console-native-fill", status);
}
static KernelPatcher::KextInfo kextIOAcceleratorFamily2 { "com.apple.iokit.IOAcceleratorFamily2", &pathIOAcceleratorFamily2, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded };
static const char *pathHDAController =
	"/System/Library/Extensions/AppleHDA.kext/Contents/PlugIns/AppleHDAController.kext/Contents/MacOS/AppleHDAController";
static KernelPatcher::KextInfo kextHDAController {
	"com.apple.driver.AppleHDAController", &pathHDAController, 1, {true}, {},
	KernelPatcher::KextInfo::Unloaded
};

static void publishHDACommandTimeout(const char *status) {
	if (auto *root = IORegistryEntry::getRegistryRoot())
		root->setProperty("asus-hda-command-timeout", status);
	SYSLOG("ngreen", "ASUS HDA command timeout: %s", status);
}

static void installHDACommandTimeout(KernelPatcher &patcher, size_t index, mach_vm_address_t address, size_t size) {
	const auto entry = patcher.solveSymbol(index,
		"__ZN18AppleHDAController24handleCodecCommandActionEP12CodecCommand");
	patcher.clearError();
	// AppleHDAController 600.2. Match the CORB doorbell, deadline arguments
	// and instruction after the relocated clock_interval_to_deadline call.
	constexpr size_t offset = 0x197;
	constexpr uint8_t expected[] = {
		0x48, 0x8b, 0x83, 0x88, 0, 0, 0, 0x66, 0x89, 0x48, 0x48,
		0x0f, 0xb7, 0x40, 0x48, 0x48, 0x8d, 0x55, 0xd0,
		0xbf, 0xe8, 0x03, 0, 0, 0xbe, 0x40, 0x42, 0x0f, 0,
		0xe8, 0, 0, 0, 0, 0x41, 0xf7, 0x04, 0x24, 0xf7, 0xff, 0xff, 0xff
	};
	if (!address || entry < address || size < offset + sizeof(expected) ||
	    entry - address > size - offset - sizeof(expected)) {
		publishHDACommandTimeout("controller-symbol-unavailable");
		return;
	}
	auto *site = reinterpret_cast<volatile uint8_t *>(entry + offset);
	const auto matches = [&] {
		for (size_t i = 0; i < sizeof(expected); ++i) {
			if (i >= 30 && i <= 33) continue; // relocated call displacement
			if (site[i] != expected[i]) return false;
		}
		return true;
	};
	if (!matches()) {
		publishHDACommandTimeout("controller-bytes-mismatch");
		return;
	}
	if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
		publishHDACommandTimeout("write-access-denied");
		return;
	}
	// Change 1000 x 1 ms to 250 x 1 ms. The driver services the response
	// ring and performs its existing timeout recovery when the wait expires.
	const bool valid = matches();
	if (valid) {
		site[20] = 0xfa;
		site[21] = 0x00;
	}
	if (MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
		publishHDACommandTimeout("write-protection-restore-error");
		return;
	}
	publishHDACommandTimeout(valid && site[20] == 0xfa && !site[21] ?
		"applied: 250 ms" : "patch-readback-failed");
}

NGreen *NGreen::callback = nullptr;

static Genx genx;
static Gen11 gen11;
static DYLDPatches dyldpatches;
static HDMI agfxhda;

static uint8_t builtin2[] = {0x00, 0x00, 0x49, 0x9A};
static uint8_t builtin3[] = {0x49, 0x9A, 0x00, 0x00};

static bool shouldForceRPLBringupPlatform(IORegistryEntry *entry) {
	auto *prop = OSDynamicCast(OSData, entry ? entry->getProperty("AAPL,ig-platform-id") : nullptr);
	if (!prop || prop->getLength() < sizeof(uint32_t)) {
		return true;
	}

	uint32_t platformId = *reinterpret_cast<const uint32_t *>(prop->getBytesNoCopy());
	// 0x8A5C0002 is undefined for the currently used TGL framebuffer path on this setup.
	return platformId == 0x8A5C0002U;
}

static bool isLegacyIGPUPropSeedingEnabled() {
	int enabled = 0;
	if (PE_parse_boot_argn("ngreenforceprops", &enabled, sizeof(enabled))) {
		return enabled != 0;
	}

	return checkKernelArgument("-ngreenforceprops");
}

static bool seedIGPUPropertiesOnEntry(IORegistryEntry *entry) {
	if (!entry) {
		return false;
	}

	bool changed = false;

	// Default fallback platform-id for RPL/TGL spoof bring-up. Only inject when missing.
	if (!entry->getProperty("AAPL,ig-platform-id")) {
		entry->setProperty("AAPL,ig-platform-id", builtin2, arrsize(builtin2));
		changed = true;
	}

	if (!entry->getProperty("device-id")) {
		entry->setProperty("device-id", builtin3, arrsize(builtin3));
		changed = true;
	}

	if (!entry->getProperty("built-in")) {
		static uint8_t builtin[] = {0x00};
		entry->setProperty("built-in", builtin, arrsize(builtin));
		changed = true;
	}

	if (!entry->getProperty("AAPL,slot-name")) {
		entry->setProperty("AAPL,slot-name", const_cast<char *>("built-in"), 9);
		changed = true;
	}

	if (!entry->getProperty("hda-gfx")) {
		entry->setProperty("hda-gfx", const_cast<char *>("onboard-1"), 10);
		changed = true;
	}

	if (!entry->getProperty("model")) {
		entry->setProperty("model", const_cast<char *>("Intel Iris Xe Graphics"), 23);
		changed = true;
	}

	if (!entry->getProperty("framebuffer-unifiedmem")) {
		static uint8_t unifiedMem[] = {0x00, 0x00, 0x00, 0x60}; // 1536 MB
		entry->setProperty("framebuffer-unifiedmem", unifiedMem, arrsize(unifiedMem));
		changed = true;
	}

	if (!entry->getProperty("saved-config")) {
		static uint8_t sconf[0xea] = {};
		entry->setProperty("saved-config", sconf, 0xea);
		changed = true;
	}

	return changed;
}

static void seedIGPUPropertiesEarly() {
	// Try common ACPI namespace variants used by laptop firmware before DeviceInfo scans.
	const char *paths[] = {
		"IOService:/AppleACPIPlatformExpert/PC00@0/IGPU@2",
		"IOService:/AppleACPIPlatformExpert/PC00@0/GFX0@2",
		"IOService:/AppleACPIPlatformExpert/PCI0@0/IGPU@2",
		"IOService:/AppleACPIPlatformExpert/PCI0@0/GFX0@2"
	};

	bool found = false;
	bool changed = false;
	for (auto path : paths) {
		auto *entry = IORegistryEntry::fromPath(path, gIOServicePlane);
		if (!entry) {
			continue;
		}
		found = true;
		if (seedIGPUPropertiesOnEntry(entry)) {
			changed = true;
		}
		entry->release();
	}

	if (found) {
		SYSLOG("ngreen", "Early IGPU pre-seed via IOService path: changed=%d", changed);
	} else {
		SYSLOG("ngreen", "Early IGPU pre-seed skipped: no IGPU path resolved before DeviceInfo");
	}
}

static const char *gAsusECDeepSleepState = "waiting-for-acpi-kext";
static void publishAsusECDeepSleepState(const char *state) {
	gAsusECDeepSleepState = state;
	if (auto *root = IORegistryEntry::getRegistryRoot()) {
		root->setProperty("asus-ec-deepsleep-build", "v2-kext-index");
		root->setProperty("asus-ec-deepsleep-state", state);
	}
}

// Opt-in experiment: match this exact ACPI instruction window; never write EC RAM.
static void installAsusECDeepSleep(KernelPatcher &patcher, size_t index, mach_vm_address_t address, size_t size) {
	if (!checkKernelArgument("-ngreenecdeepsleep")) return;
	const auto entry = patcher.solveSymbol(index,
		"__ZN23AppleACPIPlatformExpert23smcReadyNotifierHandlerEPvP9IOServiceP10IONotifier");
	const auto error = patcher.getError();
	patcher.clearError();
	if (!entry || error != KernelPatcher::Error::NoError) {
		publishAsusECDeepSleepState("symbol-unresolved");
		SYSLOG("ngreen", "ASUS EC deep sleep: skipped (symbol unresolved, error=%d)", static_cast<int>(error));
		return;
	}
	// Validate the complete window inside the notified kext before dereferencing.
	if (!address || entry < address || size < 0xA4 + 13 || entry - address > size - (0xA4 + 13)) {
		publishAsusECDeepSleepState("symbol-out-of-range");
		return;
	}
	// +0xA4: cmp eax,3; jb +0x54; mov byte [r14+0x1dc],1.
	static const uint8_t expected[] = {0x83, 0xf8, 0x03, 0x72, 0x54,
		0x41, 0xc6, 0x86, 0xdc, 0x01, 0x00, 0x00, 0x01};
	auto *site = reinterpret_cast<volatile uint8_t *>(entry + 0xA4);
	for (size_t i = 0; i < sizeof(expected); ++i) {
		if (site[i] != expected[i]) {
			publishAsusECDeepSleepState("byte-mismatch");
			SYSLOG("ngreen", "ASUS EC deep sleep: skipped (byte mismatch at +0x%lx: %02x)",
				static_cast<unsigned long>(0xA4 + i), static_cast<unsigned>(site[i]));
			return;
		}
	}
	if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
		publishAsusECDeepSleepState("write-access-denied");
		SYSLOG("ngreen", "ASUS EC deep sleep: skipped (kernel write access denied)");
		return;
	}
	// Recheck under the write lock, then change only the comparison immediate.
	bool matches = true;
	for (size_t i = 0; i < sizeof(expected); ++i)
		if (site[i] != expected[i]) matches = false;
	if (matches) site[2] = 0x01;
	const auto restore = MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
	if (restore != KERN_SUCCESS) {
		publishAsusECDeepSleepState("write-protection-restore-error");
		SYSLOG("ngreen", "ASUS EC deep sleep: ERROR restoring kernel write protection (%d)", restore);
		return;
	}
	if (!matches || site[2] != 0x01) {
		publishAsusECDeepSleepState("locked-recheck-or-readback-failed");
		SYSLOG("ngreen", "ASUS EC deep sleep: skipped/failed (locked recheck or readback)");
		return;
	}
	publishAsusECDeepSleepState("applied");
	SYSLOG("ngreen", "ASUS EC deep sleep: applied cmp Generation>=3 -> >=1 (entry+0xA4); callback execution unverified");
}

void NGreen::init() {
    callback = this;
    if (auto *root = IORegistryEntry::getRegistryRoot())
        root->setProperty("k3502za-ngreen-defaults", K3502ZADefaults::Profile);
	if (K3502ZADefaults::HdaWake) {
		const auto error = lilu.onKextLoad(&kextHDAController);
		publishHDACommandTimeout(error == LiluAPI::Error::NoError ?
			"waiting-for-controller" : "callback-registration-failed");
	}
	
	if (checkKernelArgument("-ngreenecdeepsleep")) {
		// Use the owning kext's symbol table; KernelID only describes the kernel.
		const auto error = lilu.onKextLoad(&kextACPIPlatform);
		if (error != LiluAPI::Error::NoError)
			publishAsusECDeepSleepState("callback-registration-failed");
	}
	lilu.onKextLoadForce(&kextAGDP);
	/*lilu.onKextLoadForce(&kextBacklight);
	lilu.onKextLoadForce(&kextMCCSControl);
	lilu.onKextLoadForce(&kextIOGraphics);*/
	lilu.onKextLoadForce(&kextIOAcceleratorFamily2);
	if (asusConsoleFillEnabled() || asusConsoleCscEnabled())
		lilu.onKextLoadForce(&kextIOGraphics);
	
	genx.init();
	gen11.init();
	//agfxhda.init();
	dyldpatches.init();
	
    lilu.onPatcherLoadForce(
        [](void *user, KernelPatcher &patcher) { static_cast<NGreen *>(user)->processPatcher(patcher); }, this);
    lilu.onKextLoadForce(
        nullptr, 0,
        [](void *user, KernelPatcher &patcher, size_t index, mach_vm_address_t address, size_t size) {
            static_cast<NGreen *>(user)->processKext(patcher, index, address, size);
        },
        this);
	
}


void NGreen::processPatcher(KernelPatcher &patcher) {
	armAsusShutdownMarker(patcher);
	if (checkKernelArgument("-ngreenecdeepsleep"))
		publishAsusECDeepSleepState(gAsusECDeepSleepState);
	{ extern void xePmInstall(KernelPatcher &); xePmInstall(patcher); }   // XE-PM (kern_xepm.cpp), -ngreenpm
	// Hook _cs_validate_page FIRST — before DeviceInfo which blocks
	// for >60s polling PEGP (NVIDIA dGPU) disable via processSwitchOff.
	// Without this, WindowServer starts before the hook is established
	// and CoreDisplay loads unpatched from the shared cache.
	if (!checkKernelArgument("-nbdyldoff")) {
		dyldpatches.processPatcher(patcher);
	} else {
		DBGLOG("ngreen", "DYLD patches disabled by boot argument -nbdyldoff");
	}

	// Compatibility-first default: do not force-inject IGPU properties unless explicitly requested.
	if (isLegacyIGPUPropSeedingEnabled()) {
		seedIGPUPropertiesEarly();
	} else {
		SYSLOG("ngreen", "compat mode: legacy IGPU property seeding disabled (use -ngreenforceprops to enable)");
	}

    auto *devInfo = DeviceInfo::create();
    if (devInfo) {
        devInfo->processSwitchOff();
		
		

        this->iGPU = OSDynamicCast(IOPCIDevice, devInfo->videoBuiltin);
        PANIC_COND(!this->iGPU, "ngreen", "videoBuiltin is not IOPCIDevice");
		
		// necessary without : igpu stall hang on boot
		this->iGPU->enablePCIPowerManagement(kPCIPMCSPowerStateD0);
		this->iGPU->setBusMasterEnable(true);
		this->iGPU->setMemoryEnable(true);
		

		static uint8_t builtin[] = {0x00};

		WIOKit::renameDevice(this->iGPU, "IGPU");
		WIOKit::awaitPublishing(this->iGPU);

		if (isLegacyIGPUPropSeedingEnabled()) {
			seedIGPUPropertiesOnEntry(this->iGPU);
		}
		
		static uint8_t sconf[0xea] = {};
		
		static uint8_t panel[] = {0x01, 0x00, 0x00, 0x00};
		/*static uint8_t panel1[] = {0x19, 0x01, 0x00, 0x00};
		static uint8_t panel2[] = {0x3c, 0x00, 0x00, 0x00};
		static uint8_t panel3[] = {0x11, 0x00, 0x00, 0x00};
		static uint8_t panel4[] = {0xfa, 0x00, 0x00, 0x00};

		this->iGPU->setProperty("AAPL00,PanelPowerUp", panel, arrsize(panel));
		this->iGPU->setProperty("AAPL00,PanelPowerOn", panel1, arrsize(panel1));
		this->iGPU->setProperty("AAPL00,PanelPowerDown", panel2, arrsize(panel2));
		this->iGPU->setProperty("AAPL00,PanelPowerOff", panel3, arrsize(panel3));
		this->iGPU->setProperty("AAPL00,PanelCycleDelay", panel4, arrsize(panel4));*/
		

		//this->iGPU->setProperty("@0,display-dither-support", panel, arrsize(panel));
		
		if (isLegacyIGPUPropSeedingEnabled()) {
			this->iGPU->setProperty("built-in", builtin, arrsize(builtin));
			this->iGPU->setProperty("AAPL,slot-name", const_cast<char *>("built-in"), 9);
			this->iGPU->setProperty("hda-gfx", const_cast<char *>("onboard-1"), 10);
			this->iGPU->setProperty("model", const_cast<char *>("Intel Iris Xe Graphics"), 23);

			auto *prop = OSDynamicCast(OSData, this->iGPU->getProperty("saved-config"));
			if (!prop) this->iGPU->setProperty("saved-config", sconf, 0xea);
		}
			
		//auto x = OSDynamicCast(OSData, this->iGPU->getProperty("AAPL,ig-platform-id"));
		//framebufferId = *(uint32_t*)x->getBytesNoCopy();
		
		//NETLOG("gen11", "framebufferId: = %x", framebufferId);
		//setRMMIOIfNecessary();

        this->deviceId = WIOKit::readPCIConfigValue(this->iGPU, WIOKit::kIOPCIConfigDeviceID);
        this->pciRevision = WIOKit::readPCIConfigValue(NGreen::callback->iGPU, WIOKit::kIOPCIConfigRevisionID);

        // V52: Detect real TGL vs spoofed RPL/ADL by CPU model
        // TGL-U: model 0x8C, TGL-H: model 0x8D
        // RPL-P: model 0xBA, RPL-S: model 0xBF, RPL-HX: model 0xB7
        // ADL-P: model 0x9A, ADL-S: model 0x97
        {
            uint32_t eax = 0, ebx = 0, ecx = 0, edx = 0;
            asm volatile("cpuid" : "=a"(eax), "=b"(ebx), "=c"(ecx), "=d"(edx) : "a"(1));
            uint32_t family = (eax >> 8) & 0xF;
            uint32_t model = (eax >> 4) & 0xF;
            uint32_t extModel = (eax >> 16) & 0xF;
            uint32_t stepping = eax & 0xF;
            if (family == 0x6) model |= (extModel << 4);
            this->cpuModel = model;
            this->isRealTGL = (model == 0x8C || model == 0x8D);
            SYSLOG("ngreen", "V52: CPU family=0x%x model=0x%x stepping=%u isRealTGL=%d",
                   family, model, stepping, this->isRealTGL);
        }
		
		auto gms = WIOKit::readPCIConfigValue(devInfo->videoBuiltin, WIOKit::kIOPCIConfigGraphicsControl, 0, 16) >> 8;
		
		if (gms < 0x10) {
			stolen_size = gms * 32;
		} else if (gms == 0x20 || gms == 0x30 || gms == 0x40) {
			stolen_size = gms * 32;
		} else if (gms >= 0xF0 && gms <= 0xFE) {
			stolen_size = ((gms & 0x0F) + 1) * 4;
		} else {
			SYSLOG( "ngreen", "PANIC stolen_size=0 check DVMT in bios");
		}
		if (stolen_size<128) stolen_size=128;
		stolen_size *= (1024 * 1024);
		SYSLOG("ngreen", "stolen_size 0x%x",stolen_size);
		
		if (isLegacyIGPUPropSeedingEnabled()) {
			static uint8_t unifiedMem[] = {0x00, 0x00, 0x00, 0x60};
			this->iGPU->setProperty("framebuffer-unifiedmem", unifiedMem, arrsize(unifiedMem));
		}
		
		const bool r16 = KernelPatcher::routeVirtual(this->iGPU, WIOKit::PCIConfigOffset::ConfigRead16, configRead16, &orgConfigRead16);
		const bool r32 = KernelPatcher::routeVirtual(this->iGPU, WIOKit::PCIConfigOffset::ConfigRead32, configRead32, &orgConfigRead32);
		if (auto *root = IORegistryEntry::getRegistryRoot()) {
			root->setProperty("asus-gva-pci-read32-fix", (r16 && r32) ? "v31-aligned-hi16-no-sentinel" : "v31-route-failed");
		}

        DeviceInfo::deleter(devInfo);
		

		
    } else {
        SYSLOG("ngreen", "Failed to create DeviceInfo");
    }
	
	/*KernelPatcher::RouteRequest request {"__ZN15OSMetaClassBase12safeMetaCastEPKS_PK11OSMetaClass", wrapSafeMetaCast,
		this->orgSafeMetaCast};
	PANIC_COND(!patcher.routeMultipleLong(KernelPatcher::KernelID, &request, 1), "ngreen",
		"Failed to route kernel symbols");*/
}

OSMetaClassBase *NGreen::wrapSafeMetaCast(const OSMetaClassBase *anObject, const OSMetaClass *toMeta) {
	auto ret = FunctionCast(wrapSafeMetaCast, callback->orgSafeMetaCast)(anObject, toMeta);
	if (UNLIKELY(!ret)) {
		for (const auto &ent : callback->metaClassMap) {
			if (LIKELY(ent[0] == toMeta)) {
				return FunctionCast(wrapSafeMetaCast, callback->orgSafeMetaCast)(anObject, ent[1]);
			} else if (UNLIKELY(ent[1] == toMeta)) {
				return FunctionCast(wrapSafeMetaCast, callback->orgSafeMetaCast)(anObject, ent[0]);
			}
		}
	}
	return ret;
}

bool NGreen::wrapIGAccelDeviceStart(void *that) {
	auto ret = FunctionCast(wrapIGAccelDeviceStart, callback->orgIGAccelDeviceStart)(that);
	if (!callback->isRealTGL && !ret) {
		SYSLOG("NGreen", "IOAccelF2: forcing IGAccelDevice::deviceStart success on spoofed TGL path");
		return true;
	}
	DBGLOG("NGreen", "IOAccelF2: IGAccelDevice::deviceStart returned %d", ret);
	return ret;
}

static IOLock *gBarMapLock = nullptr;
static IOSimpleLock *gIndirectMmioLock = nullptr;

static IOSimpleLock *ensureIndirectMmioLock() {
	IOSimpleLock *l = __atomic_load_n(&gIndirectMmioLock, __ATOMIC_ACQUIRE);
	if (!l) {
		l = IOSimpleLockAlloc();
		if (l) {
			IOSimpleLock *expected = nullptr;
			if (!__atomic_compare_exchange_n(&gIndirectMmioLock, &expected, l, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
				IOSimpleLockFree(l);
				l = expected;
			}
		}
	}
	return l;
}

UInt32 NGreen::readIndirectReg32(unsigned long reg) {
	if (!rmmio || !rmmioPtr) return 0;
	IOSimpleLock *lk = ensureIndirectMmioLock();
	IOInterruptState is = 0;
	if (lk) is = IOSimpleLockLockDisableInterrupt(lk);
	this->rmmioPtr[mmPCIE_INDEX2] = static_cast<UInt32>(reg);
	const UInt32 val = this->rmmioPtr[mmPCIE_DATA2];
	if (lk) IOSimpleLockUnlockEnableInterrupt(lk, is);
	return val;
}

void NGreen::writeIndirectReg32(unsigned long reg, UInt32 val) {
	if (!rmmio || !rmmioPtr) return;
	IOSimpleLock *lk = ensureIndirectMmioLock();
	IOInterruptState is = 0;
	if (lk) is = IOSimpleLockLockDisableInterrupt(lk);
	this->rmmioPtr[mmPCIE_INDEX2] = static_cast<UInt32>(reg);
	this->rmmioPtr[mmPCIE_DATA2] = val;
	if (lk) IOSimpleLockUnlockEnableInterrupt(lk, is);
}

static IOLock *ensureBarMapLock() {
	IOLock *l = __atomic_load_n(&gBarMapLock, __ATOMIC_ACQUIRE);
	if (!l) {
		l = IOLockAlloc();
		if (l) {
			IOLock *expected = nullptr;
			if (!__atomic_compare_exchange_n(&gBarMapLock, &expected, l, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
				IOLockFree(l);
				l = expected;
			}
		}
	}
	return l;
}

void NGreen::setRMMIOIfNecessary() {
	if (LIKELY(__atomic_load_n(&this->rmmioPtr, __ATOMIC_ACQUIRE) != nullptr && this->rmmio && this->rmmio->getLength()))
		return;
	IOLock *lk = ensureBarMapLock();
	if (lk) IOLockLock(lk);
	if (UNLIKELY(!this->rmmio || !this->rmmio->getLength())) {
		IOMemoryMap *m = this->iGPU ? this->iGPU->mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress0) : nullptr;
		if (m) {
			this->rmmio = m;
			__atomic_store_n(&this->rmmioPtr, reinterpret_cast<volatile uint32_t *>(m->getVirtualAddress()), __ATOMIC_RELEASE);
		}
	}
	if (lk) IOLockUnlock(lk);
}

void NGreen::setApertureIfNecessary() {
	if (LIKELY(__atomic_load_n(&this->aperturePtr, __ATOMIC_ACQUIRE) != nullptr && this->aperture && this->aperture->getLength()))
		return;
	IOLock *lk = ensureBarMapLock();
	if (lk) IOLockLock(lk);
	if (UNLIKELY(!this->aperture || !this->aperture->getLength())) {
		IOMemoryMap *m = this->iGPU ? this->iGPU->mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress2) : nullptr;
		if (m) {
			this->aperture = m;
			this->apertureLen = m->getLength();
			__atomic_store_n(&this->aperturePtr, reinterpret_cast<volatile uint32_t *>(m->getVirtualAddress()), __ATOMIC_RELEASE);
			SYSLOG("ngreen", "V201: BAR2 aperture mapped, len=0x%llx", this->apertureLen);
		} else {
			SYSLOG("ngreen", "V201: BAR2 aperture map FAILED");
		}
	}
	if (lk) IOLockUnlock(lk);
}

// V221: waitForStamp hook — delays CoreDisplay's stamp-3 wait until IntelAccelerator::start()
// has returned (and thus the GFX interrupt handler is installed). Without this, stamp 3 is
// submitted during FB init while the GFX kext hasn't started yet; the interrupt fires but sits
// unserviced for 5s, causing CoreDisplay_CreateDisplayForCGXDisplayDevice to assert.
// xe/pool (19/10): o batch do blit3d passa do fim do buffer do IOAccelCommandBufferPool2 (getBufferPtrNoInc do Tahoe
// submete o buffer pela metade quando falta espaço) e a GPU lê a página seguinte ainda com veneno 0xc01dbead.
// O TGL pede até 0x3ffe dwords de uma vez. Aqui: registra cada pool criado (quantidade, tamanho, reserva, chamador) e,
// com -ngreenxefix, garante pelo menos 128 KB por buffer (desliga com -ngreennopoolfix).
static mach_vm_address_t orgPoolInit = 0;
static bool wrapPoolInit(void *that, void *accel, void *channel, void *task, int count, int bufSize, uint32_t a,
						 uint32_t b, uint32_t c, uint32_t reserve) {
	static int fixArg = -1, nlog = 0;
	if (fixArg < 0) fixArg = (K3502ZADefaults::XeFix && !checkKernelArgument("-ngreennopoolfix")) ? 1 : 0;
	int novo = bufSize;
	// 20/10: 256 buffers x 128 KB = 32 MB por pool (um por processo) esgotava a área de endereços dos buffers de comando:
	// hang com o batch continuando numa página "scratch" (0xc01dbead) em 40c2a000. Só os pools pequenos (o do blit3d do
	// kernel, count=8) ficam com 128 KB; os grandes sobem de 4 KB para 16 KB e os de 64 KB não mudam.
	if (fixArg == 1 && bufSize > 0) {
		if (count <= 16) { if (bufSize < 0x20000) novo = 0x20000; }
		else if (bufSize < 0x4000) novo = 0x4000;
	}
	if (nlog < 40) {
		nlog++;
		IOLog("XeNG POOL[%d] init count=%d size=0x%x->0x%x a=0x%x b=0x%x c=0x%x reserve=0x%x caller=%p\n", nlog, count,
			  bufSize, novo, a, b, c, reserve, __builtin_return_address(0));
	}
	return FunctionCast(wrapPoolInit, orgPoolInit)(that, accel, channel, task, count, novo, a, b, c, reserve);
}

// xe/pool (19/10): o blit3d do TGL calcula a posição do estado (surface states, binding table) supondo que o
// comando começa num múltiplo de 64 bytes. No Tahoe o blit vem logo depois do init do contexto, em 0x...9b8, e o
// estado sai 0x18 bytes deslocado: a GPU lê a binding table vazia e o desenho nunca termina. Antes de reservas
// grandes (>= 0x400 dwords, as do blit3d), completa o buffer com MI_NOOP até o próximo múltiplo de 64.
// Campos do pool: 0x1842 índice atual, 0x40 + 24*i base da CPU do buffer i, 0x1850 limite, 0x1858 ponteiro atual.
static mach_vm_address_t orgPoolGetPtr = 0;
static void *wrapPoolGetPtr(void *that, uint32_t ndw) {
	static int fixArg = -1, nlog = 0;
	if (fixArg < 0) fixArg = (K3502ZADefaults::XeFix && !checkKernelArgument("-ngreennopoolfix")) ? 1 : 0;
	if (fixArg == 1 && that && ndw >= 0x400) {
		auto *p = static_cast<uint8_t *>(that);
		int16_t idx = *reinterpret_cast<int16_t *>(p + 0x1842);
		if (idx >= 0 && idx < 256) {
			uint64_t base = *reinterpret_cast<uint64_t *>(p + 0x40 + 24 * idx);
			uint64_t cur = *reinterpret_cast<uint64_t *>(p + 0x1858);
			uint64_t lim = *reinterpret_cast<uint64_t *>(p + 0x1850);
			uint64_t pad = (0 - (cur - base)) & 0x3f;
			const uint64_t needBytes = 4ULL * static_cast<uint64_t>(ndw);
			if (base && cur >= base && cur <= lim && pad && pad <= (lim - cur) && needBytes <= (lim - cur - pad)) {
				bzero(reinterpret_cast<void *>(cur), pad);
				*reinterpret_cast<uint64_t *>(p + 0x1858) = cur + pad;
				if (nlog < 16) {
					nlog++;
					IOLog("XeNG POOLALIGN[%d] ndw=0x%x off=0x%llx pad=0x%llx\n", nlog, ndw, cur - base, pad);
				}
			}
		}
	}
	return FunctionCast(wrapPoolGetPtr, orgPoolGetPtr)(that, ndw);
}

// xe/flipdiag (19/10): lado do IOAF2 — quantas vezes a interrupção de transação (vblank) e o timer de timeout
// chegam a rodar, e quantas transações são concluídas.
static mach_vm_address_t orgDpTxIrq = 0, orgDpTxTimeout = 0, orgDpComplete = 0, orgDpQueue = 0;
static volatile uint32_t dpTxIrqN = 0, dpTxTimeoutN = 0, dpCompleteN = 0, dpQueueN = 0;
static uint64_t wrapDpTxIrq(void *that) {
	uint32_t n = ++dpTxIrqN;
	if (n <= 24 || !(n & 4095)) IOLog("XeNG FLIP txIrq #%u (queue %u complete %u timeout %u)\n", n, dpQueueN, dpCompleteN, dpTxTimeoutN);
	return FunctionCast(wrapDpTxIrq, orgDpTxIrq)(that);
}
static uint64_t wrapDpTxTimeout(void *that, void *timer) {
	uint32_t n = ++dpTxTimeoutN;
	if (n <= 24 || !(n & 63)) IOLog("XeNG FLIP txTimeout #%u (queue %u complete %u irq %u)\n", n, dpQueueN, dpCompleteN, dpTxIrqN);
	return FunctionCast(wrapDpTxTimeout, orgDpTxTimeout)(that, timer);
}
static uint64_t wrapDpComplete(void *that, void *t) {
	uint32_t n = ++dpCompleteN;
	if (n <= 24 || !(n & 1023)) IOLog("XeNG FLIP complete #%u (queue %u)\n", n, dpQueueN);
	return FunctionCast(wrapDpComplete, orgDpComplete)(that, t);
}
static uint64_t wrapDpQueue(void *that, void *t) {
	uint32_t n = ++dpQueueN;
	uint64_t r = FunctionCast(wrapDpQueue, orgDpQueue)(that, t);
	if (n <= 24 || !(n & 1023)) IOLog("XeNG FLIP queue #%u ret=0x%x (complete %u)\n", n, (uint32_t)r, dpCompleteN);  // 19/10: era 1 linha por flip (ret nunca é 0)
	return r;
}

// xe/blitscratch2 (19/10): o scratch dos kernels blit3d ficava zerado. blit3d_initialize_scratch_space escreve pelo
// ponteiro de IOAccelSysMemory::lockForCPUAccess. Para UM objeto (gXeBlitMem, só durante a chamada feita pelo Gen11), o
// lock devolve gXeBlitCpu = CPU VA do IGSharedMappedBuffer que a GPU lê, e o unlock vira no-op.
void *volatile gXeBlitMem = nullptr, *volatile gXeBlitCpu = nullptr;
static thread_t volatile gXeBlitThread = nullptr;
static IOLock *gXeBlitLock = nullptr;
bool gXeLockRouted = false;
static mach_vm_address_t orgLockCpu = 0, orgUnlockCpu = 0;

bool xeBlitLockEnter(void *mem, void *cpu) {
	IOLock *l = __atomic_load_n(&gXeBlitLock, __ATOMIC_ACQUIRE);
	if (!l) {
		l = IOLockAlloc();
		if (l) {
			IOLock *expected = nullptr;
			if (!__atomic_compare_exchange_n(&gXeBlitLock, &expected, l, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
				IOLockFree(l);
				l = expected;
			}
		}
	}
	if (!l) return false;
	IOLockLock(l);
	__atomic_store_n(&gXeBlitCpu, cpu, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeBlitThread, current_thread(), __ATOMIC_RELAXED);
	__atomic_store_n(&gXeBlitMem, mem, __ATOMIC_RELEASE);
	return true;
}

void xeBlitLockLeave() {
	__atomic_store_n(&gXeBlitMem, nullptr, __ATOMIC_RELEASE);
	__atomic_store_n(&gXeBlitThread, nullptr, __ATOMIC_RELAXED);
	__atomic_store_n(&gXeBlitCpu, nullptr, __ATOMIC_RELAXED);
	IOLock *l = __atomic_load_n(&gXeBlitLock, __ATOMIC_ACQUIRE);
	if (l) IOLockUnlock(l);
}

static void *wrapLockCpu(void *that, void *task, uint32_t opt) {
	void *mem = __atomic_load_n(&gXeBlitMem, __ATOMIC_ACQUIRE);
	if (that && that == mem && current_thread() == __atomic_load_n(&gXeBlitThread, __ATOMIC_RELAXED)) {
		void *cpu = __atomic_load_n(&gXeBlitCpu, __ATOMIC_RELAXED);
		if (cpu) return cpu;
	}
	return FunctionCast(wrapLockCpu, orgLockCpu)(that, task, opt);
}
static uint64_t wrapUnlockCpu(void *that, void *task) {
	void *mem = __atomic_load_n(&gXeBlitMem, __ATOMIC_ACQUIRE);
	if (that && that == mem && current_thread() == __atomic_load_n(&gXeBlitThread, __ATOMIC_RELAXED) &&
	    __atomic_load_n(&gXeBlitCpu, __ATOMIC_RELAXED)) return 0;
	return FunctionCast(wrapUnlockCpu, orgUnlockCpu)(that, task);
}
// xe/noorphan (20/10): pânico "corrupt list" no iconservicesagent em IOAccelSysMemory::unorphanIt <-
// IOAccelOrphanedMemoryPool::getMemory <- IOAccelResource2::newResourceWithOptions <- new_resource. O pool de órfãos
// guarda a memória de recursos liberados para reuso; com o driver TGL (eventos/ABI de outra geração) a lista corrompe
// e memória reaproveitada pode ainda estar em uso pela GPU. getMemory -> nullptr = sempre aloca memória nova (o pool
// segue sendo podado pelo próprio IOAcceleratorFamily2). -ngreenorphanreuse desliga.
volatile uint32_t gXeOrphanMiss = 0;
static mach_vm_address_t orgOrphanGet = 0;
static void *wrapOrphanGet(void *that, void *shared, void *res, uint64_t size, void *opt) {
	(void)that; (void)shared; (void)res; (void)size; (void)opt;
	gXeOrphanMiss++;
	return nullptr;
}
// xe/orphancap (v28): when XE-NOORPHAN forces getMemory()->nullptr, Apple's default reusable SysMemory
// orphan pool retains up to hw.memsize/4 (10 GB on 40 GB RAM) for 4800 ticks (20 min) of unreachable
// PURGE=V mappings. Cap SysMemory pool init(maxBytes, timeout) so Apple's native 60s collector sweeps
// completed dead buffers promptly. Leave VidMemory pool (~0ULL, 0) untouched. -ngreennoorphancap disables.
static mach_vm_address_t orgOrphanInit = 0;
static void publishOrphanCapState(const char *status) {
	if (auto *root = IORegistryEntry::getRegistryRoot())
		root->setProperty("asus-orphan-cap-state", status);
}
static bool wrapOrphanInit(void *that, void *accel, uint64_t maxBytes, uint32_t timeout) {
	const auto d = ASUSOrphanPoolCapPolicy::evaluate(true, false, maxBytes, timeout);
	const bool ret = FunctionCast(wrapOrphanInit, orgOrphanInit)(that, accel, d.outMaxBytes, d.outTimeoutTicks);
	if (d.applied) {
		char buf[160];
		snprintf(buf, sizeof(buf), "applied origMax=%llu origTo=%u capMax=%llu capTo=%u ret=%d",
			(unsigned long long)maxBytes, timeout,
			(unsigned long long)d.outMaxBytes, d.outTimeoutTicks, ret ? 1 : 0);
		publishOrphanCapState(buf);
		IOLog("XeNG ORPHANCAP: %s\n", buf);
	}
	return ret;
}
static void publishWfsFastState(const char *status) {
	if (auto *root = IORegistryEntry::getRegistryRoot())
		root->setProperty("asus-wfs-fast-state", status);
}

static mach_vm_address_t orgWaitForStamp = 0;
static IOReturn wrapWaitForStamp(void *that, int32_t channel, unsigned int stamp, unsigned int *outStamp) {
	// V221-fast-v9b (K3502ZA boot speed optimization):
	// Before IntelAccelerator::start() returns, the GFX interrupt handler is not active yet so
	// orgWaitForStamp always burns a fixed 1s + 4s = 5s timeout before V221 fakes success anyway.
	// Acquire independent Render ForceWake bit 6 (leaves Apple bit 0 and xe-rowchk bit 5 intact),
	// short-poll RCS0 (RING_CTL valid + HEAD==TAIL across 2 consecutive 1ms samples, max 50ms),
	// always release ForceWake bit 6, publish permanent ioreg telemetry ("asus-wfs-fast-state"),
	// and release immediately once hardware ring execution is confirmed drained. Any unexpected
	// state or -ngreennowfsfast falls back cleanly to the original orgWaitForStamp + V221 path.
	static int wfsFastDisableArg = -1;
	static uint32_t wfsFastCount = 0;
	static int32_t wfsFwRef = 0;
	bool hwConfirmedIdle = false;
	uint32_t lastFwAck = 0U;
	if (!Gen11::gGfxAccelStartDone) {
		if (wfsFastDisableArg < 0)
			wfsFastDisableArg = checkKernelArgument("-ngreennowfsfast") ? 1 : 0;
		auto *cb = NGreen::callback;
		const bool isRealTgl = !cb || cb->getIsRealTGL();
		const uint64_t mmioLen = cb ? cb->mmioLength() : 0ULL;
		const bool mmioValid = cb && cb->mmioValid() && mmioLen >= (FORCEWAKE_RENDER_GEN9 + sizeof(uint32_t)) &&
			mmioLen >= (RING_MODE(RENDER_RING_BASE) + sizeof(uint32_t));
		if (ASUSBootWaitForStampPolicy::shouldAttemptFastPath(
				Gen11::gGfxAccelStartDone, isRealTgl, mmioValid, wfsFastDisableArg != 0, wfsFastCount,
				channel, stamp)) {
			__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL);
			const uint32_t fwAck = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
				[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
				[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
				[](uint32_t us) { IODelay(us); }
			);
			lastFwAck = fwAck;
			ASUSBootWaitForStampPolicy::RingSnapshot snap {0U, 0U, 0U};
			uint32_t elapsedMs = 0U;
			const bool ackOk = ASUSBootWaitForStampPolicy::forceWakeAcked(fwAck);
			const bool idle = ackOk && ASUSBootWaitForStampPolicy::pollUntilRingIdle(
				[cb]() {
					return ASUSBootWaitForStampPolicy::RingSnapshot {
						cb->readReg32(RING_CTL(RENDER_RING_BASE)),
						cb->readReg32(RING_HEAD(RENDER_RING_BASE)),
						cb->readReg32(RING_TAIL(RENDER_RING_BASE)),
					};
				},
				[](uint32_t ms) { IOSleep(ms); },
				&snap,
				&elapsedMs
			);
			hwConfirmedIdle = ackOk && idle;
			const uint32_t ringMode = ackOk ? cb->readReg32(RING_MODE(RENDER_RING_BASE)) : 0U;
			if (__atomic_sub_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL) == 0) {
				ASUSBootWaitForStampPolicy::releaseRenderForceWake(
					[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); }
				);
			}

			char statusBuf[192];
			if (ASUSBootWaitForStampPolicy::canCompleteFastPath(
					fwAck, idle, Gen11::gGfxAccelStartDone, channel, stamp)) {
				const uint32_t n = ++wfsFastCount;
				snprintf(statusBuf, sizeof(statusBuf),
					"fast-idle[%u] ch=%d stamp=%u ms=%u fwAck=0x%x ctl=0x%x head=0x%x tail=0x%x rm=0x%x",
					n, channel, stamp, elapsedMs, fwAck, snap.ctl, snap.head, snap.tail, ringMode);
				publishWfsFastState(statusBuf);
				IOLog("NGreen V221-fast: %s\n", statusBuf);
				if (outStamp) *outStamp = stamp;
				return kIOReturnSuccess;
			}
			snprintf(statusBuf, sizeof(statusBuf),
				"fallback ch=%d stamp=%u ms=%u done=%d ackOk=%d fwAck=0x%x ctl=0x%x head=0x%x tail=0x%x rm=0x%x",
				channel, stamp, elapsedMs, Gen11::gGfxAccelStartDone ? 1 : 0, ackOk ? 1 : 0,
				fwAck, snap.ctl, snap.head, snap.tail, ringMode);
			publishWfsFastState(statusBuf);
			IOLog("NGreen V221-fast: %s\n", statusBuf);
		} else {
			char statusBuf[160];
			snprintf(statusBuf, sizeof(statusBuf),
				"skipped ch=%d stamp=%u tgl=%d mmio=%d dis=%d cnt=%u",
				channel, stamp, isRealTgl ? 1 : 0, mmioValid ? 1 : 0,
				wfsFastDisableArg != 0 ? 1 : 0, wfsFastCount);
			publishWfsFastState(statusBuf);
		}
	}

	IOReturn ret = FunctionCast(wrapWaitForStamp, orgWaitForStamp)(that, channel, stamp, outStamp);
	if (ret != kIOReturnSuccess && !Gen11::gGfxAccelStartDone) {
		if (!hwConfirmedIdle && ret == ASUSBootWaitForStampPolicy::kKnownIOReturnTimeout) {
			auto *cb = NGreen::callback;
			if (cb && cb->mmioValid() &&
			    cb->mmioLength() >= (FORCEWAKE_RENDER_GEN9 + sizeof(uint32_t)) &&
			    cb->mmioLength() >= (RING_TAIL(RENDER_RING_BASE) + sizeof(uint32_t)) &&
			    !cb->getIsRealTGL()) {
				__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL);
				const uint32_t fwAck2 = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
					[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
					[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
					[](uint32_t us) { IODelay(us); }
				);
				lastFwAck = fwAck2;
				if (ASUSBootWaitForStampPolicy::forceWakeAcked(fwAck2)) {
					const ASUSBootWaitForStampPolicy::RingSnapshot snap2a {
						cb->readReg32(RING_CTL(RENDER_RING_BASE)),
						cb->readReg32(RING_HEAD(RENDER_RING_BASE)),
						cb->readReg32(RING_TAIL(RENDER_RING_BASE)),
					};
					IODelay(20);
					const ASUSBootWaitForStampPolicy::RingSnapshot snap2b {
						cb->readReg32(RING_CTL(RENDER_RING_BASE)),
						cb->readReg32(RING_HEAD(RENDER_RING_BASE)),
						cb->readReg32(RING_TAIL(RENDER_RING_BASE)),
					};
					hwConfirmedIdle = ASUSBootWaitForStampPolicy::ringIdle(snap2a) &&
						ASUSBootWaitForStampPolicy::ringIdle(snap2b);
				}
				if (__atomic_sub_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL) == 0) {
					ASUSBootWaitForStampPolicy::releaseRenderForceWake(
						[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); }
					);
				}
			}
		}
		// Only compensate known boot kIOReturnTimeout with confirmed ACK + idle ring;
		// propagate arbitrary errors (-7, bad argument, memory, etc.) verbatim.
		if (ASUSBootWaitForStampPolicy::shouldCompensateBootTimeout(
				Gen11::gGfxAccelStartDone, static_cast<int32_t>(ret),
				hwConfirmedIdle, channel, stamp)) {
			char statusBuf[192];
			snprintf(statusBuf, sizeof(statusBuf),
				"timeout-compensated ch=%d stamp=%u origRet=0x%x fwAck=0x%x",
				channel, stamp, static_cast<unsigned>(ret), lastFwAck);
			publishWfsFastState(statusBuf);
			SYSLOG("ngreen", "V221: stamp(%d,%u) kIOReturnTimeout before GFX start (hwIdle=1) — unblocking CoreDisplay",
				   channel, stamp);
			if (outStamp) *outStamp = stamp;
			return kIOReturnSuccess;
		}
		char statusBuf[192];
		snprintf(statusBuf, sizeof(statusBuf),
			"error-propagated ch=%d stamp=%u origRet=0x%x hwIdle=%d fwAck=0x%x",
			channel, stamp, static_cast<unsigned>(ret), hwConfirmedIdle ? 1 : 0, lastFwAck);
		publishWfsFastState(statusBuf);
	}
	return ret;
}

// V500: IOAccelLegacySurface::set_id_mode(uint32_t id, uint32_t mode) active fix.
// Hardware rejects mode bits covered by 0xff8073c0 with kIOReturnUnsupported.
// On non-TGL (RPL-P spoofed as TGL), strip those bits before the call so the
// GPU task gets a valid scheduling mode instead of silently failing.
static mach_vm_address_t orgSetIdMode = 0;
static IOReturn wrapSetIdMode(void *that, uint32_t id, uint32_t mode) {
    uint32_t patchedMode = mode;
    if (NGreen::callback && !NGreen::callback->getIsRealTGL())
        patchedMode = mode & ~0xff8073c0u;  // strip TGL-only preemption/mode bits

    IOReturn ret = FunctionCast(wrapSetIdMode, orgSetIdMode)(that, id, patchedMode);

    static int v500Count = 0;
    if (v500Count < 32) {
        ++v500Count;
        if (patchedMode != mode)
            SYSLOG("ngreen", "V500[%d]: set_id_mode stripped 0x%x→0x%x id=0x%x ret=0x%x",
                   v500Count, mode, patchedMode, id, ret);
        else if (ret != kIOReturnSuccess)
            SYSLOG("ngreen", "V500[%d]: set_id_mode FAILED ret=0x%x id=0x%x mode=0x%x",
                   v500Count, ret, id, mode);
    }
    return ret;
}

bool NGreen::processKext(KernelPatcher &patcher, size_t index, mach_vm_address_t address, size_t size) {
	if (kextHDAController.loadIndex != KernelPatcher::KextInfo::Unloaded &&
	    index == kextHDAController.loadIndex) {
		installHDACommandTimeout(patcher, index, address, size);
		return true;
	}
	if (checkKernelArgument("-ngreenecdeepsleep") && index == kextACPIPlatform.loadIndex) {
		installAsusECDeepSleep(patcher, index, address, size);
		return true;
	}
	if (kextIOAcceleratorFamily2.loadIndex == index) {
		SYSLOG("NGreen", "IOAccelF2: TEXT 0x%llx size 0x%lx", address, size);
		
		// ── V40: f2 FIXED based on V39 diagnostics ──
		// V39 revealed: Sonoma uses push r12; push rbx; push rax (41 54 53 50)
		// as function prologue instead of sub rsp,imm8 (48 83 ec).
		// Two matching test edx,imm32; je found at +0x38b0 and +0x102e6.
		// Patching both (count=2) to bypass capability checks.
		static const uint8_t f2_f[]  = {0x41, 0x54, 0x53, 0x50, 0xf7, 0xc2, 0x00, 0x00, 0x00, 0x00, 0x74, 0x00};
		static const uint8_t f2_m[]  = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0x00};
		static const uint8_t f2_r[]  = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xEB, 0x00};
		static const uint8_t f2_rm[] = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFF, 0x00};
		const LookupPatchPlus p2 {&kextIOAcceleratorFamily2, f2_f, f2_m, f2_r, f2_rm, 2};
		
		// necessary : without it hang on boot
		bool f2ok = p2.apply(patcher, address, size);
		patcher.clearError();
		SYSLOG("NGreen", "IOAccelF2 f2 (fixed): %s", f2ok ? "OK" : "FAILED");
		
		// ── V41: f1 FIXED based on V40 diagnostics ──
		// V40 revealed: Sonoma has jne (0x75) at -16 from mov r9d,[r15+0x284],
		// NOT je (0x74) at -2 as the original pattern assumed.
		// Code structure: cmp eax,ebx; jne +0x39; <device-specific setup>; mov r9d,[r15+0x284]
		// This is a device-ID capability check: vtable call returns ID, compared with expected.
		// NOP the jne (75 XX → 90 90) so our device 0x9A49 always falls through.
		// Pattern: jne XX; mov rax,[r15+disp32]; mov r8,[rax+disp32]; mov r9d,[r15+disp32]
		static const uint8_t f1_f[]  = {0x75, 0x00, 0x49, 0x8b, 0x87, 0x00, 0x00, 0x00, 0x00, 0x4c, 0x8b, 0x80, 0x00, 0x00, 0x00, 0x00, 0x45, 0x8b, 0x8f};
		static const uint8_t f1_m[]  = {0xFF, 0x00, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xFF, 0xFF};
		static const uint8_t f1_r[]  = {0x90, 0x90, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
		static const uint8_t f1_rm[] = {0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
		const LookupPatchPlus p1 {&kextIOAcceleratorFamily2, f1_f, f1_m, f1_r, f1_rm, 1};
		// V206: disabled IOAccelF2 f1 patch + IGAccelDevice::deviceStart hook + V181 lock
		// resolves to match Visual Ehrmanntraut's working config. Restore if regression.
		/*bool f1ok = p1.apply(patcher, address, size);
		patcher.clearError();
		SYSLOG("NGreen", "IOAccelF2 f1 (fixed): %s", f1ok ? "OK" : "FAILED");

		RouteRequestPlus routes[] = {
			{"__ZN13IGAccelDevice11deviceStartEv", wrapIGAccelDeviceStart, this->orgIGAccelDeviceStart},
		};
		if (RouteRequestPlus::routeAll(patcher, index, routes, address, size)) {
			SYSLOG("NGreen", "IOAccelF2: hooked IGAccelDevice::deviceStart");
		} else {
			patcher.clearError();
			SYSLOG("NGreen", "IOAccelF2: IGAccelDevice::deviceStart symbol not found");
		}

		// V181: resolve lockForCPUAccess / unlockForCPUAccess for Gen11 blit3d scratch init
		if (Gen11::callback) {
			SolveRequestPlus ioaf2Solve[] = {
				{"__ZN16IOAccelSysMemory16lockForCPUAccessEP4taskj", Gen11::callback->oIOAF2_lockForCPUAccess},
				{"__ZN16IOAccelSysMemory18unlockForCPUAccessEP4task", Gen11::callback->oIOAF2_unlockForCPUAccess},
			};
			if (SolveRequestPlus::solveAll(patcher, index, ioaf2Solve, address, size)) {
				SYSLOG("ngreen", "V181: IOAF2 lock/unlock resolved lock=%p unlock=%p",
				       reinterpret_cast<void *>(Gen11::callback->oIOAF2_lockForCPUAccess),
				       reinterpret_cast<void *>(Gen11::callback->oIOAF2_unlockForCPUAccess));
			} else {
				patcher.clearError();
				SYSLOG("ngreen", "V181: IOAF2 lock/unlock resolve failed");
			}
		}*/

		// V221: Hook IOAccelEventMachine2::waitForStamp to delay CoreDisplay's stamp-3 wait
		// until IntelAccelerator::start() has returned and the GFX IRQ handler is installed.
		RouteRequestPlus wfsRequest[] = {
			{"__ZN20IOAccelEventMachine212waitForStampEijPj", wrapWaitForStamp, orgWaitForStamp},
		};
		if (RouteRequestPlus::routeAll(patcher, index, wfsRequest, address, size)) {
			publishWfsFastState("hooked");
			SYSLOG("ngreen", "V221: hooked IOAccelEventMachine2::waitForStamp");
		} else {
			patcher.clearError();
			publishWfsFastState("hook-failed");
			SYSLOG("ngreen", "V221: waitForStamp hook FAILED — symbol not found");
		}

		// xe/blitscratch2: lock/unlock do IOAccelSysMemory (ver wrapLockCpu)
		if (K3502ZADefaults::XeFix && !checkKernelArgument("-ngreennoblitscratch")) {
			RouteRequestPlus lockRequest[] = {
				{"__ZN16IOAccelSysMemory16lockForCPUAccessEP4taskj", wrapLockCpu, orgLockCpu},
				{"__ZN16IOAccelSysMemory18unlockForCPUAccessEP4task", wrapUnlockCpu, orgUnlockCpu},
			};
			gXeLockRouted = RouteRequestPlus::routeAll(patcher, index, lockRequest, address, size);
			if (!gXeLockRouted) patcher.clearError();
			IOLog("XeNG BLITSCRATCH2: lock/unlockForCPUAccess %s\n", gXeLockRouted ? "hooked" : "NAO encontrados");
		}

		if (K3502ZADefaults::XeFix && !checkKernelArgument("-ngreenorphanreuse")) {
			RouteRequestPlus orphanRequest[] = {
				{"__ZN25IOAccelOrphanedMemoryPool9getMemoryEP14IOAccelShared2P16IOAccelResource2yPv", wrapOrphanGet, orgOrphanGet},
			};
			bool ok = RouteRequestPlus::routeAll(patcher, index, orphanRequest, address, size);
			if (!ok) patcher.clearError();
			IOLog("XeNG NOORPHAN: IOAccelOrphanedMemoryPool::getMemory -> sem reuso: %s\n", ok ? "hooked" : "NAO encontrado");
			if (ok && !checkKernelArgument("-ngreennoorphancap")) {
				RouteRequestPlus orphanCapRequest[] = {
					{"__ZN25IOAccelOrphanedMemoryPool4initEP22IOGraphicsAccelerator2yj", wrapOrphanInit, orgOrphanInit},
				};
				bool capOk = RouteRequestPlus::routeAll(patcher, index, orphanCapRequest, address, size);
				if (!capOk) {
					patcher.clearError();
					publishOrphanCapState("hook-failed");
				} else {
					publishOrphanCapState("hooked-pending-init");
				}
				IOLog("XeNG ORPHANCAP: IOAccelOrphanedMemoryPool::init -> %s\n", capOk ? "hooked" : "NAO encontrado");
			} else if (ok) {
				publishOrphanCapState("disabled-by-arg");
			}
		}

		// xe/pool: tamanho mínimo dos buffers de comando (ver wrapPoolInit).
		RouteRequestPlus poolRequest[] = {
			{"__ZN25IOAccelCommandBufferPool24initEP22IOGraphicsAccelerator2P15IOAccelChannel2P11IOAccelTaskiijjjj",
			 wrapPoolInit, orgPoolInit},
			{"__ZN25IOAccelCommandBufferPool217getBufferPtrNoIncEj", wrapPoolGetPtr, orgPoolGetPtr},
		};
		if (RouteRequestPlus::routeAll(patcher, index, poolRequest, address, size)) {
			IOLog("XeNG POOL: hook IOAccelCommandBufferPool2::init OK\n");
		} else {
			patcher.clearError();
			IOLog("XeNG POOL: hook IOAccelCommandBufferPool2::init FALHOU\n");
		}

		// xe/flipdiag: contadores do caminho de conclusão das transações de display
		RouteRequestPlus dpRequest[] = {
			{"__ZN18IOAccelDisplayPipe27transaction_interrupt_gatedEv", wrapDpTxIrq, orgDpTxIrq},
			{"__ZN18IOAccelDisplayPipe31transaction_timeout_timer_firedEP18IOTimerEventSource", wrapDpTxTimeout, orgDpTxTimeout},
			{"__ZN18IOAccelDisplayPipe19completeTransactionEP30IOAccelDisplayPipeTransaction2", wrapDpComplete, orgDpComplete},
			{"__ZN18IOAccelDisplayPipe23transaction_queue_gatedEP30IOAccelDisplayPipeTransaction2", wrapDpQueue, orgDpQueue},
		};
		if (K3502ZADefaults::XeFix) {
			bool ok = RouteRequestPlus::routeAll(patcher, index, dpRequest, address, size);
			if (!ok) patcher.clearError();
			IOLog("XeNG FLIP diag IOAF2 hooks: %s\n", ok ? "OK" : "FALHOU");
		}

		// V500: IOAccelLegacySurface::set_id_mode — diagnostic logger.
		RouteRequestPlus simRequest[] = {
			{"__ZN20IOAccelLegacySurface11set_id_modeEjj", wrapSetIdMode, orgSetIdMode},
		};
		if (RouteRequestPlus::routeAll(patcher, index, simRequest, address, size)) {
			SYSLOG("ngreen", "V500: hooked IOAccelLegacySurface::set_id_mode");
		} else {
			patcher.clearError();
			SYSLOG("ngreen", "V500: set_id_mode hook FAILED — symbol not found");
		}

	}  else if (kextIOGraphics.loadIndex == index) {
		installAsusConsoleFill(patcher, index, address, size);
		/*
		KernelPatcher::RouteRequest requests[] = {
				{"__ZN13IOFramebuffer25extValidateDetailedTimingEP8OSObjectPvP25IOExternalMethodArguments", wrapValidateDetailedTiming},
			};
			patcher.routeMultiple(index, requests, address, size);
			patcher.clearError();*/
		
	}  else if (kextAGDP.loadIndex == index) {
		const LookupPatchPlus patch {&kextAGDP, kAGDPBoardIDKeyOriginal, kAGDPBoardIDKeyPatched, 1};
		SYSLOG_COND(!patch.apply(patcher, address, size), "NGreen", "Failed to apply AGDP board-id patch");

		/*if (getKernelVersion() == KernelVersion::Ventura) {
			const LookupPatchPlus patch {&kextAGDP, kAGDPFBCountCheckVenturaOriginal, kAGDPFBCountCheckVenturaPatched,
				1};
			SYSLOG_COND(!patch.apply(patcher, address, size), "NGreen", "Failed to apply AGDP fb count check patch");
		} else {
			const LookupPatchPlus patch {&kextAGDP, kAGDPFBCountCheckOriginal, kAGDPFBCountCheckPatched, 1};
			SYSLOG_COND(!patch.apply(patcher, address, size), "NGreen", "Failed to apply AGDP fb count check patch");
		}*/
	}  else if (kextBacklight.loadIndex == index) {
		// V204b: re-enable AppleIntelPanel::setDisplay route + backlight string patch.
		// Friend's working version has these enabled. Sets up panel data for backlight ramp.
		KernelPatcher::RouteRequest request {"__ZN15AppleIntelPanel10setDisplayEP9IODisplay", wrapApplePanelSetDisplay,
			orgApplePanelSetDisplay};
		if (patcher.routeMultiple(kextBacklight.loadIndex, &request, 1, address, size)) {
			const UInt8 find[] = {"F%uT%04x"};
			const UInt8 replace[] = {"F%uTxxxx"};
			const LookupPatchPlus patch {&kextBacklight, find, replace, 1};
			SYSLOG_COND(!patch.apply(patcher, address, size), "NGreen", "Failed to apply backlight patch");
		}
} else if (kextMCCSControl.loadIndex == index) {
		/*KernelPatcher::RouteRequest requests[] = {
				{"__ZN25AppleMCCSControlGibraltar5probeEP9IOServicePi", wrapFunctionReturnZero},
				{"__ZN21AppleMCCSControlCello5probeEP9IOServicePi", wrapFunctionReturnZero},
			};
			patcher.routeMultiple(index, requests, address, size);
			patcher.clearError();*/
} else if (genx.processKext(patcher, index, address, size)) {
	DBGLOG("ngreen", "Processed Generation x configuration");
} else if (gen11.processKext(patcher, index, address, size)) {
        DBGLOG("ngreen", "Processed Generation 11 configuration");
    } /*else if (agfxhda.processKext(patcher, index, address, size)) {
		DBGLOG("ngreen", "Processed AppleGFXHDA");
	}*/
    return true;
}



uint16_t NGreen::configRead16(IORegistryEntry *service, uint32_t space, uint8_t offset) {
	if (callback && callback->orgConfigRead16) {
		auto result = callback->orgConfigRead16(service, space, offset);
		if (offset == WIOKit::kIOPCIConfigDeviceID && service != nullptr) {
			auto name = service->getName();
			if (name && name[0] == 'I' && name[1] == 'G' && name[2] == 'P' && name[3] == 'U' && (name[4] == '\0' || name[4] == '@')) {
				uint32_t device;
				if (WIOKit::getOSDataValue(service, "device-id", device) && device != result) {
					return device;
				}
			}
		}

		return result;
	}

	return 0;
}

uint32_t NGreen::configRead32(IORegistryEntry *service, uint32_t space, uint8_t offset) {
	if (callback && callback->orgConfigRead32) {
		auto result = callback->orgConfigRead32(service, space, offset);
		// According to lvs unaligned reads may happen (x86 32-bit PCI read at offset 0x02 aligns
		// down to 0x00 and returns (DeviceID << 16) | VendorID; preserve low-16 VendorID).
		if ((offset == WIOKit::kIOPCIConfigDeviceID || offset == WIOKit::kIOPCIConfigVendorID) && service != nullptr) {
			auto name = service->getName();
			if (name && name[0] == 'I' && name[1] == 'G' && name[2] == 'P' && name[3] == 'U' && (name[4] == '\0' || name[4] == '@')) {
				uint32_t device;
				if (WIOKit::getOSDataValue(service, "device-id", device)) {
					return ASUSPciConfigPolicy::patchIgpuConfigRead32(offset, result, device);
				}
			}
		}

		return result;
	}

	return 0;
}

size_t NGreen::wrapFunctionReturnZero() { return 0; }

struct ApplePanelData {
	const char *deviceName;
	UInt8 deviceData[36];
};

static ApplePanelData appleBacklightData[] = {
	{"F14Txxxx", {0x00, 0x11, 0x00, 0x00, 0x00, 0x34, 0x00, 0x52, 0x00, 0x73, 0x00, 0x94, 0x00, 0xBE, 0x00, 0xFA, 0x01,
					 0x36, 0x01, 0x72, 0x01, 0xC5, 0x02, 0x2F, 0x02, 0xB9, 0x03, 0x60, 0x04, 0x1A, 0x05, 0x0A, 0x06,
					 0x0E, 0x07, 0x10}},
	{"F15Txxxx", {0x00, 0x11, 0x00, 0x00, 0x00, 0x36, 0x00, 0x54, 0x00, 0x7D, 0x00, 0xB2, 0x00, 0xF5, 0x01, 0x49, 0x01,
					 0xB1, 0x02, 0x2B, 0x02, 0xB8, 0x03, 0x59, 0x04, 0x13, 0x04, 0xEC, 0x05, 0xF3, 0x07, 0x34, 0x08,
					 0xAF, 0x0A, 0xD9}},
	{"F16Txxxx", {0x00, 0x11, 0x00, 0x00, 0x00, 0x18, 0x00, 0x27, 0x00, 0x3A, 0x00, 0x52, 0x00, 0x71, 0x00, 0x96, 0x00,
					 0xC4, 0x00, 0xFC, 0x01, 0x40, 0x01, 0x93, 0x01, 0xF6, 0x02, 0x6E, 0x02, 0xFE, 0x03, 0xAA, 0x04,
					 0x78, 0x05, 0x6C}},
	{"F17Txxxx", {0x00, 0x11, 0x00, 0x00, 0x00, 0x1F, 0x00, 0x34, 0x00, 0x4F, 0x00, 0x71, 0x00, 0x9B, 0x00, 0xCF, 0x01,
					 0x0E, 0x01, 0x5D, 0x01, 0xBB, 0x02, 0x2F, 0x02, 0xB9, 0x03, 0x60, 0x04, 0x29, 0x05, 0x1E, 0x06,
					 0x44, 0x07, 0xA1}},
	{"F18Txxxx", {0x00, 0x11, 0x00, 0x00, 0x00, 0x53, 0x00, 0x8C, 0x00, 0xD5, 0x01, 0x31, 0x01, 0xA2, 0x02, 0x2E, 0x02,
					 0xD8, 0x03, 0xAE, 0x04, 0xAC, 0x05, 0xE5, 0x07, 0x59, 0x09, 0x1C, 0x0B, 0x3B, 0x0D, 0xD0, 0x10,
					 0xEA, 0x14, 0x99}},
	{"F19Txxxx", {0x00, 0x11, 0x00, 0x00, 0x02, 0x8F, 0x03, 0x53, 0x04, 0x5A, 0x05, 0xA1, 0x07, 0xAE, 0x0A, 0x3D, 0x0E,
					 0x14, 0x13, 0x74, 0x1A, 0x5E, 0x24, 0x18, 0x31, 0xA9, 0x44, 0x59, 0x5E, 0x76, 0x83, 0x11, 0xB6,
					 0xC7, 0xFF, 0x7B}},
	{"F24Txxxx", {0x00, 0x11, 0x00, 0x01, 0x00, 0x34, 0x00, 0x52, 0x00, 0x73, 0x00, 0x94, 0x00, 0xBE, 0x00, 0xFA, 0x01,
					 0x36, 0x01, 0x72, 0x01, 0xC5, 0x02, 0x2F, 0x02, 0xB9, 0x03, 0x60, 0x04, 0x1A, 0x05, 0x0A, 0x06,
					 0x0E, 0x07, 0x10}},
};

bool NGreen::wrapApplePanelSetDisplay(IOService *that, IODisplay *display) {
	static bool once = false;
	if (!once) {
		once = true;
		auto *panels = OSDynamicCast(OSDictionary, that->getProperty("ApplePanels"));
		if (panels) {
			auto *rawPanels = panels->copyCollection();
			panels = OSDynamicCast(OSDictionary, rawPanels);

			if (panels) {
				for (auto &entry : appleBacklightData) {
					auto pd = OSData::withBytes(entry.deviceData, sizeof(entry.deviceData));
					if (pd) {
						panels->setObject(entry.deviceName, pd);
						//! No release required by current AppleBacklight implementation.
					} else {
					}
				}
				that->setProperty("ApplePanels", panels);
			}

			OSSafeReleaseNULL(rawPanels);
		} else {
		}
	}

	bool ret = FunctionCast(wrapApplePanelSetDisplay, callback->orgApplePanelSetDisplay)(that, display);
	return ret;
}

