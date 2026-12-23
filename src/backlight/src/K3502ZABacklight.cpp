// K3502ZABacklight — macOS kext for the K3502ZA retrofit keyboard backlight.
//
// This machine (ASUS VivoBook K3502ZA, BIOS 312, keyboard swapped to one with
// a backlight rail) has NO standard "feature present" flag, but the verified
// WMI control path works:
//
//     DEVS(Device_ID=0x00050021, Control_status=0x80|level), level 0..3
//     DSTS(Device_ID=0x00050021) -> raw status, level = raw & 0x7F
//
// The ACPI call shape (WMNB, 20-byte payload, evaluateObject with three
// parameters) is the exact pattern already proven on this machine by
// AsusK35FanControl v1.0.8 (work/asus-fan-rpm-20261113). Nothing here writes
// to the EC, flashes the BIOS, or calls INIT/SFUN. The only writes are the
// DEVS calls explicitly requested from userspace (setProperties, admin only).
//
// Hotkeys: AppleACPIPlatform delivers ACPI device notifications to child
// nubs of the ATK device as kIOACPIMessageDeviceNotification messages. We
// record them (code + uptime) into a small ring so the userspace daemon can
// see Fn+F7 even when the EC sends no PS2 scancode. Recording is read-only.

#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOUserClient.h>
#include <IOKit/IOMessage.h>
#include <IOKit/acpi/IOACPIPlatformDevice.h>
#include <libkern/libkern.h>
#include <kern/clock.h>
#include <mach/mach_types.h>
#include "kbl_hotkey_events.h"

#define super IOService

namespace {

constexpr char BuildName[] = "kbl-k3502za-v1.1.0-prelogin";

// VoodooPS2's published kPS2M_notifyKeyPressed message ABI.
constexpr uint32_t kPS2KeyPressed = iokit_vendor_specific_msg(102);
struct PS2KeyInfo {
    uint64_t time;
    uint16_t adbKeyCode;
    bool goingDown;
    bool eatKey;
};
static_assert(sizeof(PS2KeyInfo) == 16, "Unexpected VoodooPS2 key message layout");

// ACPI/WMI constants (Windows-verified on this machine).
constexpr uint32_t kMethodDSTS = 0x53545344u; // "DSTS"
constexpr uint32_t kMethodDEVS = 0x53564544u; // "DEVS"
constexpr uint32_t kDevKbdBacklight = 0x00050021u;
constexpr uint32_t kCtrlMask = 0x80u;      // level 0..3 -> 0x80|level
constexpr uint32_t kLevelMask = 0x7Fu;

// ASUS management GUID 97845ED0-4E6D-11DE-8A39-0800200C9A66 as it appears in
// the ACPI _WDG buffer (little-endian fields).
constexpr uint8_t kMgmtGuid[16] = {
    0xD0, 0x5E, 0x84, 0x97, 0x6D, 0x4E, 0xDE, 0x11,
    0x8A, 0x39, 0x08, 0x00, 0x20, 0x0C, 0x9A, 0x66,
};

// ACPI WMI data block inside _WDG (20 bytes, matches Linux asus-wmi).
struct WmiGuidBlock {
    uint8_t  flags;        // 0
    uint8_t  reserved;     // 1
    uint8_t  guid[16];     // 2..17
    uint8_t  instance;     // 18
    uint8_t  objectId[2];  // 19..20
} __attribute__((packed));

constexpr unsigned kEventRingSize = 64;

struct EventEntry {
    uint32_t code;
    uint64_t timeNS;
};

} // namespace

class K3502ZABacklight : public IOService {
    OSDeclareDefaultStructors(K3502ZABacklight)

    IOACPIPlatformDevice *atk = nullptr;
    IOLock *lock = nullptr;
    char wmiMethod[5] = "WMNB";
    bool directMessaging = false;

    EventEntry ring[kEventRingSize];
    unsigned ringHead = 0;   // next write position
    uint32_t eventSeq = 0;
    uint32_t modifiers = 0;
    bool f6PhysicalDown = false;
    bool f6Captured = false;
    KBLHotkeyEvents hotkeys {};

    void keyboardEvent(PS2KeyInfo *info) {
        if (!info) return;
        // These eight ADB usages are the left/right Shift, Control, Option, Command keys.
        static const uint16_t modifierKeys[] = {0x38, 0x3c, 0x3b, 0x3e, 0x3a, 0x3d, 0x37, 0x36};
        for (unsigned i = 0; i < sizeof(modifierKeys) / sizeof(modifierKeys[0]); ++i) {
            if (info->adbKeyCode == modifierKeys[i]) {
                if (info->goingDown) modifiers |= 1U << i;
                else modifiers &= ~(1U << i);
                return;
            }
        }
        if (info->adbKeyCode != 0x61) return; // F6 only
        if (info->goingDown == f6PhysicalDown) {
            if (f6Captured) info->eatKey = true;
            return;
        }
        f6PhysicalDown = info->goingDown;
        if (info->goingDown) f6Captured = modifiers == 0 && !info->eatKey;
        if (!f6Captured) return;
        info->eatKey = true;
        const uint32_t seq = ++hotkeys.sequence;
        hotkeys.events[(seq - 1U) % KBL_HOTKEY_RING_SIZE] = {seq, info->goingDown ? 1U : 0U, nowNS()};
        if (hotkeys.count < KBL_HOTKEY_RING_SIZE) ++hotkeys.count;
        OSData *snapshot = OSData::withBytes(&hotkeys, sizeof(hotkeys));
        if (snapshot) {
            setProperty("F6Events", snapshot);
            snapshot->release();
            messageClients(kIOMessageServicePropertyChange);
        }
        if (!info->goingDown) f6Captured = false;
    }

    static uint64_t nowNS() {
        uint64_t absolute = 0, ns = 0;
        clock_get_uptime(&absolute);
        absolutetime_to_nanoseconds(absolute, &ns);
        return ns;
    }

    // Fail closed unless this is the audited DSDT (identical check to the one
    // in AsusK35FanControl v1.0.8 for BIOS 312 on this board).
    bool firmwareMatches(IOService *provider) {
        IORegistryEntry *parent = provider->getParentEntry(gIOServicePlane);
        if (!parent) return false;
        OSObject *object = parent->copyProperty("ACPI Tables");
        OSDictionary *tables = OSDynamicCast(OSDictionary, object);
        OSData *data = tables ? OSDynamicCast(OSData, tables->getObject("DSDT")) : nullptr;
        bool ok = false;
        if (data && data->getLength() == 539567) {
            const auto *bytes = static_cast<const uint8_t *>(data->getBytesNoCopy());
            uint64_t hash = 0xcbf29ce484222325ULL;
            uint8_t sum = 0;
            for (unsigned i = 0; i < data->getLength(); ++i) {
                hash = (hash ^ bytes[i]) * 0x100000001b3ULL;
                sum = uint8_t(sum + bytes[i]);
            }
            ok = !memcmp(bytes, "DSDT", 4) && sum == 0 && hash == 0x0e71e89b47245919ULL;
        }
        if (object) object->release();
        return ok;
    }

    // Parse _WDG to find the WMxx method for the ASUS management GUID.
    // Falls back to "WMNB" (the name this firmware uses) when parsing fails.
    void findWmiMethod() {
        snprintf(wmiMethod, sizeof(wmiMethod), "WMNB");
        if (!atk) return;
        OSObject *object = nullptr;
        if (atk->evaluateObject("_WDG", &object) != kIOReturnSuccess) {
            IOLog("K3502ZABacklight: no _WDG, using WMNB\n");
            return;
        }
        OSData *data = OSDynamicCast(OSData, object);
        if (!data) {
            if (object) object->release();
            IOLog("K3502ZABacklight: _WDG not data, using WMNB\n");
            return;
        }
        unsigned total = data->getLength() / sizeof(WmiGuidBlock);
        for (unsigned i = 0; i < total; ++i) {
            const auto *block = static_cast<const WmiGuidBlock *>(
                data->getBytesNoCopy(i * sizeof(WmiGuidBlock), sizeof(WmiGuidBlock)));
            if (block && !memcmp(block->guid, kMgmtGuid, 16)) {
                snprintf(wmiMethod, sizeof(wmiMethod), "WM%c%c",
                         block->objectId[0], block->objectId[1]);
                IOLog("K3502ZABacklight: _WDG found method %s\n", wmiMethod);
                if (object) object->release();
                return;
            }
        }
        if (object) object->release();
        IOLog("K3502ZABacklight: GUID not in _WDG, using WMNB\n");
    }

    // Proven on-machine WMI call shape (see AsusK35FanControl::wmi).
    bool wmi(uint32_t method, uint32_t devId, uint32_t value, uint32_t &result,
             IOReturn &acpiResult) {
        if (!atk) {
            acpiResult = kIOReturnNotReady;
            return false;
        }
        uint32_t arguments[5] = {devId, value, 0, 0, 0};
        OSNumber *instance = OSNumber::withNumber(0ULL, 32);
        OSNumber *operation = OSNumber::withNumber(uint64_t(method), 32);
        OSData *buffer = OSData::withBytes(arguments, sizeof(arguments));
        OSObject *output = nullptr;
        acpiResult = kIOReturnNoMemory;
        if (instance && operation && buffer) {
            OSObject *parameters[3] = {instance, operation, buffer};
            acpiResult = atk->evaluateObject(wmiMethod, &output, parameters, 3);
        }
        OSNumber *number = OSDynamicCast(OSNumber, output);
        const bool ok = acpiResult == kIOReturnSuccess && number;
        result = number ? number->unsigned32BitValue() : 0xffffffffu;
        if (output) output->release();
        if (instance) instance->release();
        if (operation) operation->release();
        if (buffer) buffer->release();
        return ok && result != 0xfffffffeu && result != 0xffffffffu;
    }

    bool applyLevel(uint32_t level, uint32_t &setResult, IOReturn &acpiResult) {
        if (level > 3) {
            setResult = 0xffffffffu;
            acpiResult = kIOReturnBadArgument;
            return false;
        }
        return wmi(kMethodDEVS, kDevKbdBacklight, kCtrlMask | level, setResult, acpiResult);
    }

    bool readRaw(uint32_t &raw, IOReturn &acpiResult) {
        return wmi(kMethodDSTS, kDevKbdBacklight, 0, raw, acpiResult);
    }

    void publishBacklightState() {
        uint32_t raw = 0, level = 0;
        IOReturn readACPI = kIOReturnNotReady;
        const bool readOk = readRaw(raw, readACPI);
        if (readOk) level = raw & kLevelMask;

        OSDictionary *d = OSDictionary::withCapacity(12);
        if (!d) return;
        OSString *b = OSString::withCString(BuildName);
        if (b) { d->setObject("Build", b); b->release(); }
        OSNumber *n;
        n = OSNumber::withNumber(uint64_t(raw), 32);
        if (n) { d->setObject("RawStatus", n); n->release(); }
        n = OSNumber::withNumber(uint64_t(level), 32);
        if (n) { d->setObject("Level", n); n->release(); }
        n = OSNumber::withNumber(uint64_t(readACPI), 32);
        if (n) { d->setObject("ReadACPIResult", n); n->release(); }
        d->setObject("ReadOK", readOk ? kOSBooleanTrue : kOSBooleanFalse);
        setProperty("BacklightState", d);
        d->release();
    }

    void recordEvent(uint32_t code) {
        const uint64_t ts = nowNS();
        IOLockLock(lock);
        ring[ringHead] = {code, ts};
        ringHead = (ringHead + 1) % kEventRingSize;
        ++eventSeq;
        const uint32_t seq = eventSeq;
        IOLockUnlock(lock);
        setProperty("AtkEventSeq", seq, 32);
        setProperty("AtkEventCode", code, 32);
        setProperty("AtkEventTimeNS", ts, 64);
        // Small ring snapshot for diagnosis via ioreg.
        EventEntry copy[kEventRingSize];
        IOLockLock(lock);
        memcpy(copy, ring, sizeof(copy));
        IOLockUnlock(lock);
        auto *log = OSData::withBytes(copy, sizeof(copy));
        if (log) {
            setProperty("AtkEventLog", log);
            log->release();
        }
        IOLog("K3502ZABacklight: ATK event 0x%02x\n", code);
    }

public:
    bool start(IOService *provider) override {
        if (!super::start(provider)) return false;
        if (!firmwareMatches(provider)) {
            IOLog("K3502ZABacklight: unexpected DSDT; refusing to attach\n");
            return false;
        }
        atk = OSDynamicCast(IOACPIPlatformDevice, provider);
        if (!atk) return false;
        atk->retain();
        findWmiMethod();
        if (atk->validateObject(wmiMethod) != kIOReturnSuccess) {
            IOLog("K3502ZABacklight: WMI method %s missing; refusing to attach\n", wmiMethod);
            atk->release();
            atk = nullptr;
            return false;
        }
        directMessaging = atk->validateObject("DMES") == kIOReturnSuccess;
        lock = IOLockAlloc();
        if (!lock) {
            atk->release();
            atk = nullptr;
            return false;
        }
        setProperty("Build", BuildName);
        setProperty("WmiMethod", wmiMethod);
        setProperty("DirectACPIMessaging", directMessaging ? kOSBooleanTrue : kOSBooleanFalse);
        setProperty("BacklightDeviceId", uint32_t(kDevKbdBacklight), 32);
        setProperty("RM,deliverNotifications", true);
        setProperty("F6HotkeyReady", true);
        OSData *initialHotkeys = OSData::withBytes(&hotkeys, sizeof(hotkeys));
        if (initialHotkeys) {
            setProperty("F6Events", initialHotkeys);
            initialHotkeys->release();
        }
        publishBacklightState();
        registerService();
        IOLog("K3502ZABacklight: attached, method=%s direct=%d; passive until requested\n",
              wmiMethod, directMessaging ? 1 : 0);
        return true;
    }

    void stop(IOService *provider) override {
        if (lock) {
            IOLockFree(lock);
            lock = nullptr;
        }
        if (atk) {
            atk->release();
            atk = nullptr;
        }
        super::stop(provider);
    }

    // ACPI device notifications (Fn hotkeys). Argument is the notify value.
    IOReturn message(uint32_t type, IOService *provider, void *argument) override {
        if (type == kPS2KeyPressed) {
            keyboardEvent(static_cast<PS2KeyInfo *>(argument));
            return kIOReturnSuccess;
        }
        if (type == kIOACPIMessageDeviceNotification && atk) {
            uint32_t code = *static_cast<const uint32_t *>(argument);
            if (!directMessaging) {
                OSNumber *arg = OSNumber::withNumber(uint64_t(code), 32);
                uint32_t translated = 0xffffffffu;
                if (atk->evaluateInteger("_WED", &translated,
                                         reinterpret_cast<OSObject **>(&arg), 1)
                    != kIOReturnSuccess) {
                    translated = 0xffffffffu;
                }
                arg->release();
                code = translated;
            }
            if (code != 0xffffffffu) recordEvent(code);
        }
        return super::message(type, provider, argument);
    }

    // Userspace control, admin only (same pattern as AsusK35FanControl).
    IOReturn setProperties(OSObject *object) override {
        if (IOUserClient::clientHasPrivilege(current_task(),
                kIOClientPrivilegeAdministrator) != kIOReturnSuccess)
            return kIOReturnNotPrivileged;
        OSDictionary *d = OSDynamicCast(OSDictionary, object);
        OSString *command = d ? OSDynamicCast(OSString, d->getObject("Command")) : nullptr;
        if (!command || !lock) return kIOReturnBadArgument;

        const bool status = command->isEqualTo("get-status");
        const bool setLevel = command->isEqualTo("set-level");
        if (!status && !setLevel) return kIOReturnBadArgument;

        if (status) {
            if (d->getCount() != 1) return kIOReturnBadArgument;
            publishBacklightState();
            return kIOReturnSuccess;
        }

        OSNumber *levelNumber = d ? OSDynamicCast(OSNumber, d->getObject("Level")) : nullptr;
        if (d->getCount() != 2 || !levelNumber || levelNumber->unsigned32BitValue() > 3)
            return kIOReturnBadArgument;

        IOLockLock(lock);
        uint32_t setResult = 0;
        IOReturn acpiResult = kIOReturnNotReady;
        const bool ok = applyLevel(levelNumber->unsigned32BitValue(), setResult, acpiResult);
        IOLockUnlock(lock);

        uint32_t raw = 0;
        IOReturn readACPI = kIOReturnNotReady;
        const bool readOk = readRaw(raw, readACPI);

        OSDictionary *state = OSDictionary::withCapacity(12);
        if (state) {
            OSString *b = OSString::withCString(BuildName);
            if (b) { state->setObject("Build", b); b->release(); }
            OSNumber *n;
            n = OSNumber::withNumber(uint64_t(setResult), 32);
            if (n) { state->setObject("SetResult", n); n->release(); }
            n = OSNumber::withNumber(uint64_t(acpiResult), 32);
            if (n) { state->setObject("SetACPIResult", n); n->release(); }
            n = OSNumber::withNumber(uint64_t(raw), 32);
            if (n) { state->setObject("RawStatus", n); n->release(); }
            n = OSNumber::withNumber(uint64_t(raw & kLevelMask), 32);
            if (n) { state->setObject("Level", n); n->release(); }
            n = OSNumber::withNumber(uint64_t(readACPI), 32);
            if (n) { state->setObject("ReadACPIResult", n); n->release(); }
            state->setObject("SetOK", ok ? kOSBooleanTrue : kOSBooleanFalse);
            state->setObject("ReadOK", readOk ? kOSBooleanTrue : kOSBooleanFalse);
            setProperty("BacklightState", state);
            state->release();
        }
        IOLog("K3502ZABacklight: set-level %u -> set=%d setResult=0x%08x raw=0x%08x\n",
              levelNumber->unsigned32BitValue(), ok ? 1 : 0, setResult, raw);
        return ok ? kIOReturnSuccess : kIOReturnIOError;
    }
};

OSDefineMetaClassAndStructors(K3502ZABacklight, IOService)

extern "C" kern_return_t K3502ZABacklight_start(kmod_info_t *, void *) {
    return KERN_SUCCESS;
}
extern "C" kern_return_t K3502ZABacklight_stop(kmod_info_t *, void *) {
    return KERN_SUCCESS;
}
