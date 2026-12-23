#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
#include <IOKit/IOWorkLoop.h>
#include <IOKit/IOTimerEventSource.h>
#include <IOKit/acpi/IOACPIPlatformDevice.h>
#include <IOKit/IOLib.h>
#include <kern/clock.h>
#include <mach/mach_types.h>
#include <libkern/libkern.h>
#include "LeasePolicy.hpp"

class AsusK35FanControl : public IOService {
    OSDeclareDefaultStructors(AsusK35FanControl)
    IOACPIPlatformDevice *atk = nullptr, *ec = nullptr;
    IOLock *mutex = nullptr;
    IOWorkLoop *loop = nullptr;
    IOTimerEventSource *timer = nullptr;
    bool timerAdded = false, stopping = true;
    unsigned retries = 0;
    K35Fan::Lease<AsusK35FanControl> lease;
    K35Fan::Result lastResult = K35Fan::NoLease;
    uint32_t rawProfile = 0xffffffffu;
    IOReturn lastACPI = kIOReturnSuccess;

    static uint64_t nowNS() {
        uint64_t absolute = 0, ns = 0;
        clock_get_uptime(&absolute);
        absolutetime_to_nanoseconds(absolute, &ns);
        return ns;
    }
    bool firmwareMatches(IOService *provider) {
        // Fail closed on any different DSDT. FNV is an accidental-identity
        // guard, not a cryptographic authenticity check. The release manifest
        // separately carries the original table's SHA256.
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
    bool wmi(uint32_t method, uint32_t value, uint32_t &result) {
        if (!atk) return false;
        uint32_t arguments[5] = {0x00110019, value, 0, 0, 0};
        OSNumber *instance = OSNumber::withNumber(0ULL, 32);
        OSNumber *operation = OSNumber::withNumber(uint64_t(method), 32);
        OSData *buffer = OSData::withBytes(arguments, sizeof(arguments));
        OSObject *output = nullptr;
        lastACPI = kIOReturnNoMemory;
        if (instance && operation && buffer) {
            OSObject *parameters[3] = {instance, operation, buffer};
            lastACPI = atk->evaluateObject("WMNB", &output, parameters, 3);
        }
        OSNumber *number = OSDynamicCast(OSNumber, output);
        bool ok = lastACPI == kIOReturnSuccess && number;
        result = number ? number->unsigned32BitValue() : 0xffffffffu;
        if (output) output->release();
        if (instance) instance->release();
        if (operation) operation->release();
        if (buffer) buffer->release();
        return ok && result != 0xfffffffeu && result != 0xffffffffu;
    }
    static void number(OSDictionary *d, const char *key, uint64_t value) {
        OSNumber *n = OSNumber::withNumber(value, 64);
        if (n) { d->setObject(key, n); n->release(); }
    }
    static void string(OSDictionary *d, const char *key, const char *value) {
        OSString *s = OSString::withCString(value);
        if (s) { d->setObject(key, s); s->release(); }
    }
    IOReturn publishRawTelemetry() {
        // Audited DSDT ECW1 fields only. No mailbox transactions, EC address
        // scanning, port I/O, PWM changes or factory-preset changes here.
        if (!ec) return kIOReturnNotReady;
        OSDictionary *d = OSDictionary::withCapacity(12);
        OSDictionary *errors = OSDictionary::withCapacity(6);
        if (!d || !errors) {
            if (d) d->release();
            if (errors) errors->release();
            return kIOReturnNoMemory;
        }
        string(d, "Build", "k35fan-v1.1-raw-telemetry");
        string(d, "Source", "Audited DSDT ECW1 fields; unvalidated fan telemetry");
        d->setObject("RPMValidated", kOSBooleanFalse);
        number(d, "BeginAwakeNanoseconds", nowNS());
        const char *fields[] = {"F0TS", "F1TS", "F0CS", "F1CS", "PCPT"};
        unsigned failed = 0;
        for (unsigned i = 0; i < sizeof(fields) / sizeof(fields[0]); ++i) {
            UInt32 value = 0;
            IOReturn r = ec->evaluateInteger(fields[i], &value);
            number(errors, fields[i], uint32_t(r));
            if (r == kIOReturnSuccess) number(d, fields[i], value);
            else ++failed;
        }
        // A second tach read makes rollover/change during sampling visible.
        UInt32 again = 0;
        IOReturn r = ec->evaluateInteger("F0TS", &again);
        number(errors, "F0TSSecondRead", uint32_t(r));
        if (r == kIOReturnSuccess) number(d, "F0TSSecondRead", again);
        else ++failed;
        number(d, "EndAwakeNanoseconds", nowNS());
        number(d, "FailedReads", failed);
        d->setObject("ReadResults", errors);
        bool published = setProperty("RawFanTelemetry", d);
        errors->release(); d->release();
        return !published ? kIOReturnNoMemory : (failed ? kIOReturnIOError : kIOReturnSuccess);
    }
    void publishState() {
        OSDictionary *d = OSDictionary::withCapacity(18);
        if (!d) return;
        uint32_t current = 0;
        bool valid = readMode(current);
        string(d, "Build", "k35fan-v1.1-raw-telemetry");
        d->setObject("FirmwareMatched", kOSBooleanTrue);
        d->setObject("ProfileValid", valid ? kOSBooleanTrue : kOSBooleanFalse);
        d->setObject("LeaseActive", lease.active ? kOSBooleanTrue : kOSBooleanFalse);
        d->setObject("Stopping", stopping ? kOSBooleanTrue : kOSBooleanFalse);
        d->setObject("RecoveryRequired", lease.active && retries >= 3 ? kOSBooleanTrue : kOSBooleanFalse);
        number(d, "RawProfileStatus", rawProfile);
        if (valid) number(d, "CurrentMode", current);
        if (lease.active) number(d, "OriginalMode", lease.original);
        number(d, "RemainingAwakeSeconds", lease.remaining(nowNS()));
        number(d, "SampleAwakeNanoseconds", nowNS());
        number(d, "LastACPIResult", uint32_t(lastACPI));
        number(d, "RestoreRetries", retries);
        string(d, "LastResult", K35Fan::resultName(lastResult));
        if (ec) {
            UInt32 value = 0;
            OSNumber *index = OSNumber::withNumber(0ULL, 32);
            if (index) {
                OSObject *params[1] = {index};
                OSObject *output = nullptr;
                IOReturn r = ec->evaluateObject("FS_C", &output, params, 1);
                OSNumber *rpm = OSDynamicCast(OSNumber, output);
                if (r == kIOReturnSuccess && rpm && rpm->unsigned32BitValue() <= 20000)
                    number(d, "CPUFanRPM", rpm->unsigned32BitValue());
                if (output) output->release();
                index->release();
            }
            if (ec->evaluateInteger("RT_M", &value) == kIOReturnSuccess && value <= 125)
                number(d, "ECReportedCPUTemperatureC", value);
        }
        setProperty("State", d);
        d->release();
    }
    void scheduleRecoveryOrExpiry() {
        if (!timer || stopping || !lease.active || retries >= 3) return;
        uint32_t seconds = lease.remaining(nowNS());
        if (timer->setTimeoutMS(seconds ? seconds * 1000 : 2000) != kIOReturnSuccess) {
            // Do not keep an unbounded boost if the expiry cannot be armed.
            (void)lease.restore(*this);
            retries = 3;
            lastResult = K35Fan::RestoreFailed;
            publishState();
        }
    }
    static void timerAction(OSObject *owner, IOTimerEventSource *) {
        auto *self = OSDynamicCast(AsusK35FanControl, owner);
        if (!self || !self->mutex) return;
        IOLockLock(self->mutex);
        if (!self->stopping && self->lease.active) {
            if (self->lease.expired(nowNS())) {
                self->lastResult = self->lease.restore(*self);
                if (self->lease.active) ++self->retries;
            }
            self->publishState();
            self->scheduleRecoveryOrExpiry();
        }
        IOLockUnlock(self->mutex);
    }
    void releaseResources() {
        if (timer) {
            timer->cancelTimeout();
            if (timerAdded && loop) loop->removeEventSource(timer);
            timerAdded = false;
            timer->release(); timer = nullptr;
        }
        if (loop) { loop->release(); loop = nullptr; }
        if (ec) { ec->release(); ec = nullptr; }
        if (atk) { atk->release(); atk = nullptr; }
    }
    static IOReturn mapResult(K35Fan::Result r) {
        switch (r) {
            case K35Fan::Ok: case K35Fan::NoLease: case K35Fan::AlreadyPerformance:
            case K35Fan::ExternalChange: return kIOReturnSuccess;
            case K35Fan::Busy: return kIOReturnBusy;
            case K35Fan::InvalidDuration: return kIOReturnBadArgument;
            default: return kIOReturnIOError;
        }
    }
public:
    bool readMode(uint32_t &value) {
        uint32_t raw = 0xffffffffu;
        bool ok = wmi(0x53545344, 0, raw); // DSTS -> original GQFS, no INIT or DEVS.
        rawProfile = raw;
        value = raw & 0xff;
        return ok && (raw & 0x00030000u) == 0x00030000u && value <= 2;
    }
    bool writeMode(uint32_t value) {
        if (value > 2 || stopping) return false;
        uint32_t result = 0;
        return wmi(0x53564544, value, result) && result == 1; // DEVS -> original FANL.
    }
    bool start(IOService *provider) override {
        if (!IOService::start(provider)) return false;
        if (!firmwareMatches(provider)) {
            IOLog("AsusK35FanControl: unexpected DSDT; refusing to attach\n");
            return false;
        }
        atk = OSDynamicCast(IOACPIPlatformDevice, provider);
        if (!atk) return false;
        atk->retain();
        if (atk->validateObject("WMNB") != kIOReturnSuccess ||
            atk->validateObject("GQFS") != kIOReturnSuccess ||
            atk->validateObject("FANL") != kIOReturnSuccess) {
            releaseResources(); return false;
        }
        mutex = IOLockAlloc();
        loop = IOWorkLoop::workLoop();
        timer = IOTimerEventSource::timerEventSource(this, timerAction);
        if (!mutex || !loop || !timer || loop->addEventSource(timer) != kIOReturnSuccess) {
            releaseResources(); return false;
        }
        timerAdded = true;
        IORegistryEntry *entry = IORegistryEntry::fromPath("IOService:/AppleACPIPlatformExpert/EC0");
        ec = OSDynamicCast(IOACPIPlatformDevice, entry);
        if (entry && !ec) entry->release();
        stopping = false;
        publishState(); // Read only. No default preset is applied on loading.
        registerService();
        IOLog("AsusK35FanControl: matched audited firmware; passive until a root command\n");
        return true;
    }
    IOReturn setProperties(OSObject *object) override {
        if (IOUserClient::clientHasPrivilege(current_task(), kIOClientPrivilegeAdministrator) != kIOReturnSuccess)
            return kIOReturnNotPrivileged;
        OSDictionary *d = OSDynamicCast(OSDictionary, object);
        OSString *command = d ? OSDynamicCast(OSString, d->getObject("Command")) : nullptr;
        if (!command || !mutex) return kIOReturnBadArgument;
        bool boost = command->isEqualTo("boost");
        bool restore = command->isEqualTo("restore");
        bool status = command->isEqualTo("status");
        bool telemetry = command->isEqualTo("telemetry");
        if ((!boost && !restore && !status && !telemetry) || d->getCount() != (boost ? 2u : 1u))
            return kIOReturnBadArgument;
        OSNumber *seconds = boost ? OSDynamicCast(OSNumber, d->getObject("Seconds")) : nullptr;
        if (boost && (!seconds || seconds->unsigned64BitValue() > 600 || seconds->unsigned64BitValue() < 30))
            return kIOReturnBadArgument;
        IOLockLock(mutex);
        if (stopping) { IOLockUnlock(mutex); return kIOReturnNotReady; }
        if (telemetry) {
            // Unlike status, this branch cannot expire/restore a preset lease.
            IOReturn result = publishRawTelemetry();
            IOLockUnlock(mutex);
            return result;
        }
        if (boost) {
            lastResult = lease.begin(*this, seconds->unsigned32BitValue(), nowNS());
            if (lastResult != K35Fan::Busy) retries = 0;
        } else if (restore) {
            lastResult = lease.restore(*this);
            // A requested restore must retry promptly on failure, rather than
            // waiting out the original boost duration.
            if (lease.active) lease.deadline = nowNS();
            retries = 0;
        } else if (lease.expired(nowNS()) && retries < 3) {
            lastResult = lease.restore(*this);
            if (lease.active) ++retries;
        }
        publishState();
        scheduleRecoveryOrExpiry();
        IOReturn result = status ? kIOReturnSuccess : mapResult(lastResult);
        IOLockUnlock(mutex);
        return result;
    }
    void stop(IOService *provider) override {
        if (timer) timer->cancelTimeout();
        if (mutex) {
            IOLockLock(mutex);
            // Restore before disabling writes; no power-management hooks are installed.
            if (!stopping && lease.active) lastResult = lease.restore(*this);
            stopping = true;
            IOLockUnlock(mutex);
        }
        releaseResources();
        IOService::stop(provider);
    }
    void free() override {
        releaseResources();
        if (mutex) { IOLockFree(mutex); mutex = nullptr; }
        IOService::free();
    }
};
OSDefineMetaClassAndStructors(AsusK35FanControl, IOService)

extern "C" kern_return_t AsusK35FanControl_start(kmod_info_t *, void *) { return KERN_SUCCESS; }
extern "C" kern_return_t AsusK35FanControl_stop(kmod_info_t *, void *) { return KERN_SUCCESS; }
