#pragma once

#include <IOKit/IOLocks.h>
#include <IOKit/IORegistryEntry.h>
#include <IOKit/pci/IOPCIDevice.h>
#include <libkern/libkern.h>

namespace SavedDisplayConfig {

constexpr char Variable[] = "aapl,pci";
constexpr char Property[] = "saved-config";
constexpr unsigned PayloadLength = 0xea;
constexpr size_t CallOffset = 0x77bab;
constexpr uint8_t Original[] = {
    0x49, 0x8b, 0xb7, 0x60, 0x0c, 0x00, 0x00, // mov 0xc60(%r15), %rsi
    0x49, 0x8b, 0x06,                         // mov (%r14), %rax
    0x4c, 0x89, 0xf7,                         // mov %r14, %rdi
    0x4c, 0x89, 0xe2,                         // mov %r12, %rdx
    0x48, 0x89, 0xd9,                         // mov %rbx, %rcx
    0xff, 0x90, 0xf8, 0x09, 0x00, 0x00        // call *0x9f8(%rax)
};
constexpr size_t HelperAddressOffset = 15;
IOLock *writeLock {};
const IORegistryPlane *deviceTree {};

template <typename T> struct Retained {
    T *object;
    ~Retained() { if (object) object->release(); }
};

bool appendDevicePath(OSData *record, IORegistryEntry *device) {
    IORegistryEntry *ancestors[16] {};
    size_t count = 0;
    for (auto *entry = device; entry; entry = entry->getParentEntry(deviceTree)) {
        if (count == arrsize(ancestors))
            return false;
        ancestors[count++] = entry;
    }
    // The top two entries are the registry root and the DeviceTree plane root.
    if (count < 3)
        return false;
    for (size_t index = count - 2; index > 0; --index) {
        auto *entry = ancestors[index - 1];
        const auto *location = entry->getLocation(deviceTree);
        const auto *component = location ? location : entry->getName(deviceTree);
        if (!component || !*component ||
            !record->appendBytes(location ? "/@" : "/", location ? 2 : 1) ||
            !record->appendBytes(component, static_cast<unsigned>(strlen(component))))
            return false;
    }
    return record->appendByte(0, 1);
}

bool appendPayload(OSData *record, const uint8_t *bytes) {
    for (unsigned index = 0; index < PayloadLength;) {
        const auto value = bytes[index++];
        if (value != 0 && value != 0xff) {
            if (!record->appendByte(value, 1))
                return false;
            continue;
        }
        unsigned run = 1;
        while (index < PayloadLength && run < 127 && bytes[index] == value) {
            ++index;
            ++run;
        }
        const uint8_t escaped[] = {0xff, static_cast<uint8_t>((value & 0x80) | run)};
        if (!record->appendBytes(escaped, sizeof(escaped)))
            return false;
    }
    return record->appendByte(0, 1);
}

const uint8_t *nextField(const uint8_t *start, const uint8_t *end) {
    if (start == end)
        return nullptr;
    const auto *terminator = static_cast<const uint8_t *>(memchr(start, 0, static_cast<size_t>(end - start)));
    return terminator ? terminator + 1 : nullptr;
}

IOReturn preserveOtherRecords(OSData *result, const OSData *old, IORegistryEntry *device) {
    if (!old || !old->getLength())
        return kIOReturnSuccess;
    const auto *cursor = static_cast<const uint8_t *>(old->getBytesNoCopy());
    const auto *end = cursor + old->getLength();
    while (cursor != end) {
        const auto *name = nextField(cursor, end);
        const auto *value = name ? nextField(name, end) : nullptr;
        const auto *next = value ? nextField(value, end) : nullptr;
        if (!next || name == cursor + 1 || value == name + 1)
            return kIOReturnBadMedia;

        bool replace = false;
        if (!strcmp(reinterpret_cast<const char *>(name), Property)) {
            Retained<IORegistryEntry> owner {IORegistryEntry::fromPath(
                reinterpret_cast<const char *>(cursor), deviceTree)};
            replace = owner.object == device;
        }
        if (!replace && !result->appendBytes(cursor, static_cast<unsigned>(next - cursor)))
            return kIOReturnNoMemory;
        cursor = next;
    }
    return kIOReturnSuccess;
}

IOReturn writeRecord(IORegistryEntry *device, const uint8_t *bytes) {
    Retained<IORegistryEntry> options {IORegistryEntry::fromPath("/options", deviceTree)};
    if (!options.object)
        return kIOReturnNotReady;
    Retained<const OSSymbol> variable {OSSymbol::withCString(Variable)};
    if (!variable.object)
        return kIOReturnNoMemory;

    Retained<OSObject> previous {options.object->copyProperty(variable.object)};
    const auto *old = OSDynamicCast(OSData, previous.object);
    if (previous.object && !old)
        return kIOReturnBadMedia;
    Retained<OSData> result {OSData::withCapacity(512)};
    if (!result.object)
        return kIOReturnNoMemory;
    auto status = preserveOtherRecords(result.object, old, device);
    if (status != kIOReturnSuccess)
        return status;
    const unsigned pathOffset = result.object->getLength();
    if (!appendDevicePath(result.object, device))
        return kIOReturnNoResources;
    const auto *path = static_cast<const char *>(result.object->getBytesNoCopy()) + pathOffset;
    Retained<IORegistryEntry> owner {IORegistryEntry::fromPath(path, deviceTree)};
    if (owner.object != device)
        return kIOReturnNotFound;
    if (!result.object->appendBytes(Property, sizeof(Property)) || !appendPayload(result.object, bytes))
        return kIOReturnNoMemory;
    if (old && old->isEqualTo(result.object))
        return kIOReturnSuccess;
    if (!options.object->setProperty(variable.object, result.object))
        return kIOReturnIOError;
    Retained<OSObject> readback {options.object->copyProperty(variable.object)};
    const auto *stored = OSDynamicCast(OSData, readback.object);
    return stored && stored->isEqualTo(result.object) ? kIOReturnSuccess : kIOReturnIOError;
}

IOReturn save(IORegistryEntry *provider, const OSData *data, const OSSymbol *name) {
    IOReturn status = kIOReturnBadArgument;
    auto *gpu = OSDynamicCast(IOPCIDevice, provider);
    const auto *deviceName = gpu && deviceTree ? gpu->getName(deviceTree) : nullptr;
    if (deviceName && !strcmp(deviceName, "IGPU") && name && name->isEqualTo(Property) &&
        data && data->getLength() == PayloadLength) {
        const auto *bytes = static_cast<const uint8_t *>(data->getBytesNoCopy());
        if (bytes && bytes[0] == 'G') {
            IOLockLock(writeLock);
            status = writeRecord(gpu, bytes);
            IOLockUnlock(writeLock);
        }
    }
    if (auto *root = IORegistryEntry::getRegistryRoot())
        root->setProperty("K3502ZA-SavedConfigStatus", static_cast<uint32_t>(status), 32);
    SYSLOG("panelwm", "saved-config NVRAM write returned 0x%x", static_cast<unsigned>(status));
    return status;
}

bool install(uint8_t *image, size_t size) {
    deviceTree = IORegistryEntry::getPlane("IODeviceTree");
    if (!writeLock || !deviceTree || size < CallOffset + sizeof(Original) ||
        memcmp(image + CallOffset, Original, sizeof(Original)))
        return false;
    uint8_t replacement[] = {
        0x49, 0x8b, 0xbf, 0x60, 0x0c, 0x00, 0x00, // mov 0xc60(%r15), %rdi
        0x48, 0x89, 0xde,                         // mov %rbx, %rsi
        0x4c, 0x89, 0xe2,                         // mov %r12, %rdx
        0x48, 0xb8, 0, 0, 0, 0, 0, 0, 0, 0,     // movabs helper, %rax
        0xff, 0xd0                                // call *%rax
    };
    static_assert(sizeof(replacement) == sizeof(Original), "in-place call");
    const auto target = reinterpret_cast<uintptr_t>(save);
    memcpy(replacement + HelperAddressOffset, &target, sizeof(target));
    memcpy(image + CallOffset, replacement, sizeof(replacement));
    return true;
}
}
