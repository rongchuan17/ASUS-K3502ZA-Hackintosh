#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
#include <IOKit/IOWorkLoop.h>
#include <IOKit/IOTimerEventSource.h>
#include <IOKit/acpi/IOACPIPlatformDevice.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOMessage.h>
#include <IOKit/pwr_mgt/RootDomain.h>
#include <kern/clock.h>
#include <kern/thread_call.h>
#include <mach/mach_types.h>
#include <libkern/libkern.h>
#include <VirtualSMCSDK/kern_vsmcapi.hpp>
#include "LeasePolicy.hpp"
#include "FanTachometer.hpp"
#include "ManualFanPolicy.hpp"

static constexpr char BuildName[] = "k35fan-v1.0.8-smc-control";

class K35FanActual : public VirtualSMCValue {
    const volatile uint8_t *const tachometer;
    const bool *const available;

public:
    K35FanActual(const volatile uint8_t *tachometer, const bool *available)
        : tachometer(tachometer), available(available) {}

protected:
    SMC_RESULT readAccess() override {
        // VirtualSMC can read keys under a spin lock. This only reads the
        // already mapped EC RAM, without AML evaluation or a blocking lock.
        if (!__atomic_load_n(available, __ATOMIC_ACQUIRE)) return SmcNotReadable;
        uint32_t count = 0, rpm = 0;
        if (!K35Fan::readTachometer(tachometer, count) || !K35Fan::decodeTachometer(count, rpm))
            return SmcNotReadable;
        K35Fan::encodeFpe2(uint16_t(rpm), data);
        return SmcSuccess;
    }
};

class AsusK35FanControl;

class K35FanCommand : public VirtualSMCValue {
public:
    enum Kind { Mode, Target, LegacyMode };
    K35FanCommand(AsusK35FanControl *driver, Kind kind) : driver(driver), kind(kind) {}
    SMC_RESULT update(const SMC_DATA *src) override;
protected:
    SMC_RESULT readAccess() override;
private:
    AsusK35FanControl *const driver;
    const Kind kind;
};

class AsusK35FanControl : public IOService {
    OSDeclareDefaultStructors(AsusK35FanControl)
    friend class K35FanCommand;
    IOACPIPlatformDevice *atk = nullptr, *ec = nullptr;
    IOLock *mutex = nullptr;
    IOWorkLoop *loop = nullptr;
    IOTimerEventSource *timer = nullptr;
    IOMemoryMap *tachometerMap = nullptr;
    const volatile uint8_t *tachometer = nullptr;
    bool tachometerAvailable = false;
    IONotifier *smcNotifier = nullptr;
    bool smcSubmissionAttempted = false;
    VirtualSMCAPI::Plugin smcPlugin {"AsusK35FanControl", 108, VirtualSMCAPI::Version, {}, {}};
    thread_call_t manualWorker = nullptr;
    IONotifier *powerNotifier = nullptr;
    uint32_t manualRequest = 0;
    bool acceptsManual = false, sleeping = false, ownsManual = false;
    bool factoryFullBlast = false;
    static constexpr uint32_t PolicyAddresses[] = {0x0523, 0x0524};
    uint8_t savedPolicy[2] {};
    uint8_t originalDuty = 0, currentDuty = 0;
    unsigned manualRestoreRetries = 0;
    uint32_t initialTemperature = 0;
    uint32_t filteredRPM = 0;
    uint64_t nextManualUpdate = 0;
    bool timerAdded = false, stopping = true;
    unsigned retries = 0;
    K35Fan::Lease<AsusK35FanControl> lease;
    K35Fan::Lease<AsusK35FanControl> fullBlastLease;
    K35Fan::Result lastResult = K35Fan::NoLease;
    uint32_t rawProfile = 0xffffffffu;
    uint16_t minimumRPM = 0, maximumRPM = 0;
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
    static bool submitSMC(void *context, void *, IOService *smc, IONotifier *) {
        auto *self = static_cast<AsusK35FanControl *>(context);
        if (!smc || !smc->metaCast("VirtualSMC") ||
            __atomic_exchange_n(&self->smcSubmissionAttempted, true, __ATOMIC_ACQ_REL))
            return false;
        const IOReturn result = smc->callPlatformFunction(
            VirtualSMCAPI::SubmitPlugin, true, self, &self->smcPlugin, nullptr, nullptr);
        self->setProperty("FanSMCSubmissionResult", uint32_t(result), 32);
        return result == kIOReturnSuccess;
    }
    bool addFanRangeKey(SMC_KEY key, uint16_t rpm) {
        SMC_DATA encoded[2];
        K35Fan::encodeFpe2(rpm, encoded);
        return VirtualSMCAPI::addKey(key, smcPlugin.data,
            VirtualSMCAPI::valueWithData(encoded, sizeof(encoded), SmcKeyTypeFpe2, nullptr,
                SMC_KEY_ATTRIBUTE_CONST | SMC_KEY_ATTRIBUTE_READ));
    }
    bool addCommandKey(SMC_KEY key, K35FanCommand::Kind kind, SMC_KEY_TYPE type, uint8_t size) {
        constexpr SMC_DATA initial[2] {};
        auto *value = new K35FanCommand(this, kind);
        return value && VirtualSMCAPI::addKey(key, smcPlugin.data,
            VirtualSMCAPI::valueWithData(initial, size, type, value,
                SMC_KEY_ATTRIBUTE_READ | SMC_KEY_ATTRIBUTE_WRITE));
    }
    void startTachometer() {
        // The exact DSDT was already checked. ECW1 is SystemMemory at
        // 0xFE0D0380 and F0TS starts at offset 0x68.
        auto *descriptor = IOMemoryDescriptor::withPhysicalAddress(0xFE0D03E8, 2, kIODirectionIn);
        if (!descriptor) return;
        tachometerMap = descriptor->map(kIOMapAnywhere | kIOMapInhibitCache | kIOMapReadOnly);
        descriptor->release();
        if (!tachometerMap) return;
        tachometer = reinterpret_cast<const volatile uint8_t *>(tachometerMap->getVirtualAddress());
        if (!tachometer) return;
        __atomic_store_n(&tachometerAvailable, true, __ATOMIC_RELEASE);

        constexpr SMC_DATA initial[2] {};
        auto *actual = new K35FanActual(tachometer, &tachometerAvailable);
        if (!actual) return;
        auto *value = VirtualSMCAPI::valueWithData(initial, sizeof(initial), SmcKeyTypeFpe2, actual);
        if (!VirtualSMCAPI::addKey(SMC_MAKE_KEY('F','0','A','c'), smcPlugin.data, value))
            return;
        // GQFS exposes the same hardware selector used by FANL. These keys
        // describe nominal running targets across all factory profiles.
        uint32_t mode = 0;
        const bool hasControl = manualWorker && powerNotifier;
        if (readMode(mode)) {
            minimumRPM = K35Fan::factoryMinimumRPM();
            maximumRPM = K35Fan::factoryMaximumRPM(rawProfile);
            if (hasControl && !addCommandKey(SMC_MAKE_KEY('F','0','M','d'),
                    K35FanCommand::Mode, SmcKeyTypeUint8, 1)) return;
            if (!addFanRangeKey(SMC_MAKE_KEY('F','0','M','n'), minimumRPM) ||
                !addFanRangeKey(SMC_MAKE_KEY('F','0','M','x'), maximumRPM))
                return;
            if (hasControl && !addCommandKey(SMC_MAKE_KEY('F','0','T','g'),
                    K35FanCommand::Target, SmcKeyTypeFpe2, 2)) return;
        }
        // Keys above are added in alphabetical order. Only fan 0 is populated.
        if (!VirtualSMCAPI::addKey(SMC_MAKE_KEY('F','N','u','m'), smcPlugin.data,
                VirtualSMCAPI::valueWithUint8(1, nullptr, SMC_KEY_ATTRIBUTE_CONST | SMC_KEY_ATTRIBUTE_READ)))
            return;
        if (hasControl && maximumRPM && !addCommandKey(SMC_MAKE_KEY('F','S','!',' '),
                K35FanCommand::LegacyMode, SmcKeyTypeUint16, 2)) return;
        __atomic_store_n(&acceptsManual, hasControl && maximumRPM, __ATOMIC_RELEASE);
        smcNotifier = VirtualSMCAPI::registerHandler(submitSMC, this);
    }
    bool evaluateFan(const char *method, uint32_t first, uint32_t &result,
                     const uint8_t *second = nullptr) {
        if (!ec) return false;
        auto *argument = OSNumber::withNumber(uint64_t(first), 32);
        auto *value = second ? OSNumber::withNumber(uint64_t(*second), 32) : nullptr;
        OSObject *parameters[] = {argument, value};
        const bool ok = argument && (!second || value) &&
            ec->evaluateInteger(method, &result, parameters, second ? 2 : 1) == kIOReturnSuccess;
        if (argument) argument->release();
        if (value) value->release();
        return ok;
    }
    bool readFanByte(const char *method, uint32_t address, uint8_t &byte) {
        uint32_t value = 0;
        if (!evaluateFan(method, address, value) || value > 0xff) return false;
        byte = uint8_t(value);
        return true;
    }
    bool writeFanByte(const char *method, uint32_t address, uint8_t value) {
        uint32_t result = 0;
        return evaluateFan(method, address, result, &value) && result == 1;
    }
    void setManualResult(const char *result) {
        setProperty("ManualFanResult", result);
    }
    bool hasManualControl() const {
        return ownsManual || factoryFullBlast || fullBlastLease.active;
    }
    bool restoreManual() {
        if (!ownsManual) return true;
        bool restored = true;
        for (unsigned i = 0; i < 2; ++i) {
            const uint32_t address = PolicyAddresses[i];
            uint8_t policy = 0;
            const bool read = readFanByte("RR_M", address, policy);
            if (read && policy == K35Fan::restorePolicy(policy, savedPolicy[i])) continue;
            // Preserve unrelated changes when readback is available.
            (void)writeFanByte("WR_M", address,
                read ? K35Fan::restorePolicy(policy, savedPolicy[i]) : savedPolicy[i]);
            if (!readFanByte("RR_M", address, policy) ||
                policy != K35Fan::restorePolicy(policy, savedPolicy[i])) restored = false;
        }
        if (!restored) return false;
        ownsManual = false;
        return true;
    }
    bool restoreFactoryFullBlast() {
        factoryFullBlast = false;
        removeProperty("ManualFanFactoryProfile");
        if (fullBlastLease.active) {
            const auto result = fullBlastLease.restore(*this);
            setProperty("ManualFanFactoryResult", K35Fan::resultName(result));
            publishState();
        }
        return !fullBlastLease.active;
    }
    void abortManual(const char *reason, bool fault = false) {
        __atomic_store_n(&manualRequest, fault ? K35Fan::ManualFaultBit : 0, __ATOMIC_RELEASE);
        finishManual(reason);
    }
    void finishManual(const char *reason) {
        setManualResult(reason);
        removeProperty("ManualFanTargetRPM");
        removeProperty("ManualFanMeasuredRPM");
        removeProperty("ManualFanDuty");
        removeProperty("ManualFanFilteredRPM");
        filteredRPM = 0;
        const bool manualRestored = restoreManual();
        const bool factoryRestored = restoreFactoryFullBlast();
        if (manualRestored && factoryRestored) {
            manualRestoreRetries = 0;
            nextManualUpdate = 0;
            setProperty("ManualFanRecoveryRequired", kOSBooleanFalse);
        } else {
            ++manualRestoreRetries;
            setProperty("ManualFanRecoveryRequired", kOSBooleanTrue);
            if (manualRestoreRetries == 3) IOLog("AsusK35FanControl: automatic fan restore unconfirmed\n");
        }
    }
    const char *beginManual(uint32_t temperature) {
        uint8_t configuration = 0, routing = 0, outputMode = 0;
        if (lease.active) return "manual-factory-boost-active";
        if (!readFanByte("RR_M", 0x0520, configuration) ||
            !readFanByte("RR_M", 0x0521, routing) ||
            !readFanByte("RR_M", PolicyAddresses[0], savedPolicy[0]) ||
            !readFanByte("RR_M", PolicyAddresses[1], savedPolicy[1]) ||
            !readFanByte("RR_M", 0x9030, outputMode)) return "manual-firmware-state-read-failed";
        setProperty("ManualFanOriginalPolicy0", savedPolicy[0], 32);
        setProperty("ManualFanOriginalPolicy1", savedPolicy[1], 32);
        if (!K35Fan::supportsManual(configuration, routing, savedPolicy[0], outputMode))
            return "manual-firmware-state-rejected";
        if (!readFanByte("RF_O", 0, originalDuty)) return "manual-initial-duty-read-failed";
        if (!originalDuty || originalDuty > K35Fan::MaximumDuty)
            return "manual-initial-duty-out-of-range";
        initialTemperature = temperature;
        currentDuty = originalDuty;
        ownsManual = true;
        for (unsigned i = 0; i < 2; ++i) {
            const uint8_t manual = K35Fan::manualPolicy(savedPolicy[i]);
            if (manual != savedPolicy[i] && !writeFanByte("WR_M", PolicyAddresses[i], manual))
                return "manual-policy-write-failed";
        }
        if (!manualPolicyConfirmed()) return "manual-policy-unconfirmed";
        if (!writeFanByte("WF_O", 0, originalDuty)) return "manual-initial-duty-write-failed";
        return nullptr;
    }
    bool manualPolicyConfirmed() {
        for (unsigned i = 0; i < 2; ++i) {
            uint8_t policy = 0;
            if (!readFanByte("RR_M", PolicyAddresses[i], policy) ||
                policy != K35Fan::manualPolicy(savedPolicy[i])) return false;
        }
        return true;
    }
    void updateFactoryFullBlast(uint32_t target) {
        if (!factoryFullBlast) {
            if (lease.active) {
                abortManual("manual-factory-boost-active", true);
                return;
            }
            // Restore both automatic policy bits before letting the firmware
            // change profiles and select its own fan output.
            if (!restoreManual()) {
                abortManual("automatic-policy-restore-failed", true);
                return;
            }
            const auto result = fullBlastLease.begin(*this);
            setProperty("ManualFanFactoryResult", K35Fan::resultName(result));
            if (result != K35Fan::Ok && result != K35Fan::AlreadyPerformance) {
                abortManual("factory-full-blast-start-failed", true);
                return;
            }
            factoryFullBlast = true;
            filteredRPM = 0;
            removeProperty("ManualFanDuty");
            removeProperty("ManualFanFilteredRPM");
            setProperty("ManualFanFactoryProfile", fullBlastLease.Performance, 32);
            publishState();
        } else {
            uint32_t mode = 0;
            if (!readMode(mode) || mode != fullBlastLease.Performance) {
                abortManual("factory-full-blast-profile-unconfirmed", true);
                return;
            }
        }
        uint32_t count = 0, rpm = 0;
        if (tachometer && K35Fan::readTachometer(tachometer, count) &&
            K35Fan::decodeTachometer(count, rpm))
            setProperty("ManualFanMeasuredRPM", rpm, 32);
        else
            removeProperty("ManualFanMeasuredRPM");
        setProperty("ManualFanTargetRPM", target, 32);
        setManualResult("factory-full-blast-thermal");
    }
    void updateManual(uint32_t target) {
        uint32_t temperature = 0;
        if (!ec || ec->evaluateInteger("RT_M", &temperature) != kIOReturnSuccess)
            temperature = 0;
        if (temperature && temperature <= K35Fan::MaxValidTemperatureC)
            setProperty("ManualFanTemperatureC", temperature, 32);
        else
            removeProperty("ManualFanTemperatureC");
        if (K35Fan::useFactoryPerformance(temperature, target, maximumRPM, factoryFullBlast)) {
            updateFactoryFullBlast(target);
            return;
        }
        if (factoryFullBlast && !restoreFactoryFullBlast()) {
            abortManual("factory-full-blast-restore-failed", true);
            return;
        }
        if (!temperature || temperature > K35Fan::MaxValidTemperatureC) {
            abortManual("automatic-temperature-read-failed", true);
            return;
        }
        if (temperature >= K35Fan::MaxManualTemperatureC) {
            abortManual("automatic-temperature-limit", true);
            return;
        }
        if (!K35Fan::manualTemperatureAllowed(temperature, initialTemperature,
                ownsManual && currentDuty < originalDuty)) {
            abortManual("automatic-temperature-rise", true);
            return;
        }
        uint32_t count = 0, rpm = 0;
        if (!tachometer || !K35Fan::readTachometer(tachometer, count) ||
            !K35Fan::decodeTachometer(count, rpm) || !rpm) {
            abortManual("automatic-tachometer-invalid", true);
            return;
        }
        if (!ownsManual) {
            if (const char *failure = beginManual(temperature)) {
                abortManual(failure, true);
                return;
            }
        }
        uint8_t duty = 0;
        const uint8_t floor = K35Fan::minimumManualDuty(originalDuty);
        filteredRPM = K35Fan::filterRPM(filteredRPM, rpm);
        const uint8_t requestedDuty = K35Fan::nextDuty(currentDuty, floor, filteredRPM, target);
        if (!K35Fan::manualTemperatureAllowed(temperature, initialTemperature, requestedDuty < originalDuty)) {
            abortManual("automatic-temperature-rise", true);
            return;
        }
        if (!manualPolicyConfirmed()) {
            abortManual("manual-policy-changed", true);
            return;
        }
        if (requestedDuty != currentDuty && !writeFanByte("WF_O", 0, requestedDuty)) {
            abortManual("manual-duty-write-failed", true);
            return;
        }
        if (!readFanByte("RF_O", 0, duty)) {
            abortManual("manual-duty-read-failed", true);
            return;
        }
        if (duty != requestedDuty) {
            setProperty("ManualFanRejectedRequestedDuty", requestedDuty, 32);
            setProperty("ManualFanRejectedReadbackDuty", duty, 32);
            abortManual("manual-duty-readback-mismatch", true);
            return;
        }
        currentDuty = duty;
        setProperty("ManualFanDuty", currentDuty, 32);
        setProperty("ManualFanMeasuredRPM", rpm, 32);
        setProperty("ManualFanFilteredRPM", filteredRPM, 32);
        setProperty("ManualFanTargetRPM", target, 32);
        setManualResult(duty == floor && filteredRPM > target + K35Fan::RPMDeadband ? "manual-lower-limit" :
            duty == K35Fan::MaximumDuty && filteredRPM + K35Fan::RPMDeadband < target ?
                "manual-upper-limit" : "manual");
    }
    static void runManual(thread_call_param_t context, thread_call_param_t) {
        auto *self = static_cast<AsusK35FanControl *>(context);
        IOLockLock(self->mutex);
        if (!self->stopping && !self->sleeping) {
            const uint32_t request = __atomic_load_n(&self->manualRequest, __ATOMIC_ACQUIRE);
            const uint32_t target = request & K35Fan::ManualRPMMask;
            const uint64_t now = nowNS();
            if ((request & K35Fan::ManualModeBit) && target &&
                (!self->hasManualControl() || !self->manualRestoreRetries)) {
                if (now >= self->nextManualUpdate) {
                    self->updateManual(target);
                    self->nextManualUpdate = nowNS() + K35Fan::ManualUpdateIntervalNS;
                }
            } else if (self->hasManualControl() && (self->manualRestoreRetries < 3 || !request)) {
                self->finishManual(request & K35Fan::ManualFaultBit ? "automatic-recovery" : "automatic");
                self->nextManualUpdate = nowNS() + K35Fan::ManualUpdateIntervalNS;
            }
            const uint32_t pending = __atomic_load_n(&self->manualRequest, __ATOMIC_ACQUIRE);
            const bool targetPending = (pending & K35Fan::ManualModeBit) &&
                (pending & K35Fan::ManualRPMMask);
            if (self->manualRestoreRetries < 3 && (self->hasManualControl() || targetPending)) {
                uint64_t deadline = 0, absolute = 0;
                clock_get_uptime(&absolute);
                const uint64_t current = nowNS();
                nanoseconds_to_absolutetime(self->nextManualUpdate > current ?
                    self->nextManualUpdate - current : 1000000ULL, &deadline);
                deadline += absolute;
                thread_call_enter_delayed(self->manualWorker, deadline);
            }
        }
        IOLockUnlock(self->mutex);
    }
    static IOReturn manualPower(void *context, void *, UInt32 message, IOService *,
                                void *argument, vm_size_t) {
        auto *self = static_cast<AsusK35FanControl *>(context);
        if (message == kIOMessageSystemWillSleep || message == kIOMessageSystemWillPowerOff ||
            message == kIOMessageSystemWillRestart) {
            __atomic_store_n(&self->acceptsManual, false, __ATOMIC_RELEASE);
            IOLockLock(self->mutex);
            self->sleeping = true;
            if (self->hasManualControl()) self->abortManual("automatic-power-transition");
            else __atomic_store_n(&self->manualRequest, 0, __ATOMIC_RELEASE);
            IOLockUnlock(self->mutex);
            if (message == kIOMessageSystemWillSleep && argument)
                acknowledgeSleepWakeNotification(static_cast<sleepWakeNote *>(argument)->powerRef);
        } else if (message == kIOMessageSystemHasPoweredOn || message == kIOMessageSystemWillNotSleep) {
            IOLockLock(self->mutex);
            self->sleeping = false;
            if (!self->stopping && self->maximumRPM) {
                if (self->hasManualControl()) {
                    self->manualRestoreRetries = 0;
                    thread_call_enter(self->manualWorker);
                }
                __atomic_store_n(&self->acceptsManual, true, __ATOMIC_RELEASE);
            }
            IOLockUnlock(self->mutex);
        }
        return kIOReturnSuccess;
    }
    void addTachometerSample(OSDictionary *d) {
        uint32_t count = 0, rpm = 0;
        if (!__atomic_load_n(&tachometerAvailable, __ATOMIC_ACQUIRE) ||
            !K35Fan::readTachometer(tachometer, count)) return;
        number(d, "F0TS", count);
        if (K35Fan::decodeTachometer(count, rpm)) number(d, "CPUFanRPM", rpm);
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
        string(d, "Build", BuildName);
        string(d, "Source", "K3502ZA BIOS 312 ECW1 and native EC tachometer conversion");
        number(d, "BeginAwakeNanoseconds", nowNS());
        addTachometerSample(d);
        const char *fields[] = {"F1TS", "F0CS", "F1CS", "PCPT"};
        unsigned failed = 0;
        for (unsigned i = 0; i < sizeof(fields) / sizeof(fields[0]); ++i) {
            UInt32 value = 0;
            IOReturn r = ec->evaluateInteger(fields[i], &value);
            number(errors, fields[i], uint32_t(r));
            if (r == kIOReturnSuccess) number(d, fields[i], value);
            else ++failed;
        }
        number(d, "EndAwakeNanoseconds", nowNS());
        number(d, "FailedReads", failed);
        d->setObject("ReadResults", errors);
        bool published = setProperty("RawFanTelemetry", d);
        errors->release(); d->release();
        return published ? kIOReturnSuccess : kIOReturnNoMemory;
    }
    IOReturn publishControlReadback() {
        if (!ec) return kIOReturnNotReady;
        auto *snapshot = OSDictionary::withCapacity(14);
        if (!snapshot) return kIOReturnNoMemory;
        string(snapshot, "Build", BuildName);
        number(snapshot, "BeginAwakeNanoseconds", nowNS());
        // Read-only firmware methods. RR_M shares AML's MUEC lock with
        // the firmware thermal-profile methods. Never call WF_O here.
        const struct {
            const char *key;
            const char *method;
            uint32_t address;
        } reads[] = {
            {"FanDutyReadback", "RF_O", 0},
            {"FanConfiguration", "RR_M", 0x0520},
            {"FanRouting", "RR_M", 0x0521},
            {"AutomaticControl", "RR_M", 0x0523},
            {"AutomaticControlSecondary", "RR_M", 0x0524},
            {"FanOutputMode", "RR_M", 0x9030},
            {"FirmwareRPMLow", "RR_M", 0x9056},
            {"FirmwareRPMHigh", "RR_M", 0x9057},
        };
        for (const auto &read : reads) {
            auto *argument = OSNumber::withNumber(uint64_t(read.address), 32);
            if (!argument) {
                snapshot->release();
                return kIOReturnNoMemory;
            }
            OSObject *parameters[] = {argument};
            UInt32 value = 0;
            const IOReturn result = ec->evaluateInteger(read.method, &value, parameters, 1);
            argument->release();
            if (result == kIOReturnSuccess && value <= 0xff) {
                number(snapshot, read.key, value);
            } else {
                string(snapshot, "FailedField", read.key);
                number(snapshot, "ACPIResult", uint32_t(result));
                if (result == kIOReturnSuccess) number(snapshot, "FirmwareResult", value);
                break;
            }
        }
        addTachometerSample(snapshot);
        number(snapshot, "EndAwakeNanoseconds", nowNS());
        const bool published = setProperty("FanControlReadback", snapshot);
        snapshot->release();
        return published ? kIOReturnSuccess : kIOReturnNoMemory;
    }
    void publishState() {
        OSDictionary *d = OSDictionary::withCapacity(18);
        if (!d) return;
        uint32_t current = 0;
        bool valid = readMode(current);
        string(d, "Build", BuildName);
        if (maximumRPM) {
            number(d, "FactoryMinimumRunningRPM", minimumRPM);
            number(d, "FactoryMaximumTargetRPM", maximumRPM);
        }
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
        addTachometerSample(d);
        if (ec) {
            UInt32 value = 0;
            if (ec->evaluateInteger("RT_M", &value) == kIOReturnSuccess &&
                value <= K35Fan::MaxValidTemperatureC)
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
        if (ec) {
            manualWorker = thread_call_allocate_with_options(
                runManual, this, THREAD_CALL_PRIORITY_KERNEL, THREAD_CALL_OPTIONS_ONCE);
            if (manualWorker) powerNotifier = registerPrioritySleepWakeInterest(manualPower, this);
        }
        startTachometer();
        publishState(); // Read only. No default preset is applied on loading.
        registerService();
        IOLog("AsusK35FanControl: matched audited firmware; passive until a control request\n");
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
        bool controlReadback = command->isEqualTo("control-readback");
        if ((!boost && !restore && !status && !telemetry && !controlReadback) ||
            d->getCount() != (boost ? 2u : 1u))
            return kIOReturnBadArgument;
        OSNumber *seconds = boost ? OSDynamicCast(OSNumber, d->getObject("Seconds")) : nullptr;
        if (boost && (!seconds || seconds->unsigned64BitValue() > 600 || seconds->unsigned64BitValue() < 30))
            return kIOReturnBadArgument;
        IOLockLock(mutex);
        if (stopping) { IOLockUnlock(mutex); return kIOReturnNotReady; }
        if (telemetry || controlReadback) {
            // These requests do not expire or restore a preset lease.
            IOReturn result = telemetry ? publishRawTelemetry() : publishControlReadback();
            IOLockUnlock(mutex);
            return result;
        }
        if (boost) {
            lastResult = hasManualControl() || (__atomic_load_n(&manualRequest, __ATOMIC_ACQUIRE) & K35Fan::ManualModeBit)
                ? K35Fan::Busy : lease.begin(*this, seconds->unsigned32BitValue(), nowNS());
            if (lastResult != K35Fan::Busy) retries = 0;
        } else if (restore) {
            if (hasManualControl() || __atomic_load_n(&manualRequest, __ATOMIC_ACQUIRE)) {
                if (sleeping) {
                    IOLockUnlock(mutex);
                    return kIOReturnNotReady;
                }
                manualRestoreRetries = 0;
                abortManual("automatic");
                if (hasManualControl()) thread_call_enter(manualWorker);
                if (!lease.active) {
                    const IOReturn result = hasManualControl() ? kIOReturnIOError : kIOReturnSuccess;
                    IOLockUnlock(mutex);
                    return result;
                }
            }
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
        __atomic_store_n(&acceptsManual, false, __ATOMIC_RELEASE);
        if (smcNotifier) { smcNotifier->remove(); smcNotifier = nullptr; }
        if (powerNotifier) { powerNotifier->remove(); powerNotifier = nullptr; }
        __atomic_store_n(&tachometerAvailable, false, __ATOMIC_RELEASE);
        if (timer) timer->cancelTimeout();
        if (mutex) {
            IOLockLock(mutex);
            if (hasManualControl() && !sleeping) abortManual("automatic-driver-stop");
            else __atomic_store_n(&manualRequest, 0, __ATOMIC_RELEASE);
            if (!stopping && lease.active) lastResult = lease.restore(*this);
            stopping = true;
            IOLockUnlock(mutex);
        }
        if (manualWorker) thread_call_cancel_wait(manualWorker);
        releaseResources();
        IOService::stop(provider);
    }
    void free() override {
        releaseResources();
        // VirtualSMC retains this service after submission, so the mapping
        // remains alive even if a key read was already in flight during stop.
        if (tachometerMap) tachometerMap->release();
        if (manualWorker) thread_call_free(manualWorker);
        if (mutex) { IOLockFree(mutex); mutex = nullptr; }
        IOService::free();
    }
};
OSDefineMetaClassAndStructors(AsusK35FanControl, IOService)

SMC_RESULT K35FanCommand::readAccess() {
    const uint32_t request = __atomic_load_n(&driver->manualRequest, __ATOMIC_ACQUIRE);
    const uint8_t manual = (request & K35Fan::ManualModeBit) ? 1 : 0;
    if (kind == Target) {
        K35Fan::encodeFpe2(uint16_t(request & K35Fan::ManualRPMMask), data);
    } else if (kind == LegacyMode) {
        data[0] = 0;
        data[1] = manual;
    } else {
        data[0] = manual;
    }
    return SmcSuccess;
}

SMC_RESULT K35FanCommand::update(const SMC_DATA *src) {
    // SMC can call this from a nonblocking context. Queue the hardware work.
    if (!__atomic_load_n(&driver->acceptsManual, __ATOMIC_ACQUIRE)) return SmcNotWritable;
    uint32_t value = kind == Mode ? src[0] : (uint32_t(src[0]) << 8) | src[1];
    if (kind == Target) {
        value >>= 2;
        if (value < driver->minimumRPM || value > driver->maximumRPM) return SmcBadParameter;
    } else if (value > 1) {
        return SmcBadParameter;
    }
    auto *request = &driver->manualRequest;
    uint32_t old = __atomic_load_n(request, __ATOMIC_RELAXED);
    uint32_t next;
    const bool autoMode = kind != Target && value == 0;
    do {
        if ((old & K35Fan::ManualFaultBit) && !autoMode) return SmcNotWritable;
        next = kind == Target ? K35Fan::setManualTarget(old, value)
            : K35Fan::setManualMode(old, value != 0);
    } while (!__atomic_compare_exchange_n(request, &old, next, false,
                __ATOMIC_RELEASE, __ATOMIC_RELAXED));
    if (!__atomic_load_n(&driver->acceptsManual, __ATOMIC_ACQUIRE)) {
        __atomic_store_n(request, 0, __ATOMIC_RELEASE);
        return SmcNotWritable;
    }
    thread_call_enter(driver->manualWorker);
    return SmcSuccess;
}

extern "C" kern_return_t AsusK35FanControl_start(kmod_info_t *, void *) { return KERN_SUCCESS; }
extern "C" kern_return_t AsusK35FanControl_stop(kmod_info_t *, void *) { return KERN_SUCCESS; }
