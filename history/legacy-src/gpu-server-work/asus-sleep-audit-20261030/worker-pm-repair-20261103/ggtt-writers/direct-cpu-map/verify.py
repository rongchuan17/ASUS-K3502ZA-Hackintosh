#!/usr/bin/env python3
"""Exact native CPU-image checks and an address-translation model. No hardware I/O."""
from pathlib import Path
import hashlib
import json
import random
import runpy

OUT = Path(__file__).resolve().parent
AUDIT = OUT.parents[2]
WORK = AUDIT.parent
ROOT = WORK.parent
Image = runpy.run_path(str(AUDIT / "aux-vdd-contract-audit-20261102/macho_read.py"))["Image"]
tgl = Image(WORK / "asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics",
            "BA3AA1C0-FE6B-33B3-9D85-73F848394E3D")
acc = Image(AUDIT / "worker-pm-audit-20261031/IOAcceleratorFamily2-ANALYSIS-ONLY-KC-view.macho",
            "6C4A16B1-66DC-3A8B-9F0B-D3E027B16EB1")
source_path = AUDIT / "fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp"
green_path = source_path.with_name("kern_green.cpp")
source = source_path.read_bytes()
green = green_path.read_bytes()
assert hashlib.sha256(source).hexdigest() == "544f3c2229b8de74a92a956641252c9189f710076e08a0bb51bbaace63fbbce4"
assert hashlib.sha256(green).hexdigest() == "8a8860e6e46e888105db096cc0a561f633206a6241a3c0f85a277d5f57c067fd"
assert hashlib.sha256(tgl.data).hexdigest() == "1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2"
assert hashlib.sha256(acc.data).hexdigest() == "00670beabde2e739a15f4bcef6f40b6710cbf2ed89543fdb48c7243a95682477"
checks = []


def exact(image, address, expected, meaning):
    wanted = bytes.fromhex(expected)
    actual = image.read(address, len(wanted))
    assert actual == wanted, (meaning, hex(address), actual.hex())
    checks.append({"image_uuid": image.uuid, "address": hex(address), "bytes": expected,
                   "meaning": meaning, "passed": True})


checks.append(tgl.call(0x7bb6c, 0x10924))
exact(tgl, 0x7bb71, "49898598000000", "Native context stores newly owned IGSharedMappedBuffer at ctx+0x98")
exact(tgl, 0x10b60, "554889e5488b47385dc3", "IGSharedMappedBuffer::getVirtualAddress returns mapped CPU VA at buffer+0x38")
exact(tgl, 0x10a02, "49894738", "Shared buffer initialization stores lockForCPUAccess result in buffer+0x38")
exact(tgl, 0x13c44, "488b45c848894320", "IGMappedBuffer init stores requested allocation length at +0x20")
exact(tgl, 0x13e8e, "554889e5488b4730488b40185dc3", "getMemory resolves buffer+0x30 map -> map+0x18 IOAccelSysMemory; it does not return CPU bytes")
exact(tgl, 0x13e9c, "554889e5488b4730488b4018488b80d00000005d", "getMemoryDescriptor resolves same SysMemory+0xD0 descriptor")
exact(tgl, 0x7bbdb, "498bbd98000000e8794ff9ff", "Native RCS path loads ctx+0x98 and obtains persistent CPU VA")
exact(tgl, 0x7c186, "4c89ff4881c700100000488d3509430400ba40010000e800000000", "Native init copies RCS LRI template into CPU image+0x1000 without aperture remap")
exact(tgl, 0x7c3d2, "488bbf98000000e88247f9ff", "Native restoreFromSafeImage obtains same context CPU mapping")
exact(tgl, 0x7c3ed, "4c89ef4889c64c89fae800000000", "Native restore copies full context image through CPU pointer")
exact(tgl, 0x7c5be, "488bbf98000000e89645f9ff89981c100000", "Native updateRingTail writes directly to shared CPU VA+0x101C")
exact(tgl, 0x7c6c8, "48c7839800000000000000", "Native context free clears its shared-buffer field after release path")
exact(tgl, 0x10b07, "48c7433800000000", "Shared-buffer free clears CPU VA after native unlock path")
exact(tgl, 0x3a7ab, "498b8d89000000", "Native submitExecList consumes the current context descriptor; fixed slot0x19 is not a native universal constant")
exact(acc, 0x14bba582, "488bbb88010000", "SysMemory reuses cached kernel CPU mapping at +0x188")
exact(acc, 0x14bba58e, "488bbbd000000031d24489f14531c04531c9e8a75c45eb", "Missing kernel map is created from the owned SysMemory+0xD0 descriptor")
exact(acc, 0x14bba5a8, "48898388010000", "New kernel CPU map is cached at +0x188")
exact(acc, 0x14bba5b8, "ff8390010000488b07ff9018010000", "CPU-access lock increments reference count and gets virtual address from cached mapping")

# Existing source maps the whole BAR2 with no added GPU offset.
green_text = green.decode()
start = green_text.index("void NGreen::setApertureIfNecessary()")
stop = green_text.index("\n}", start) + 2
aperture = green_text[start:stop]
assert "mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress2)" in aperture
assert "reinterpret_cast<volatile uint32_t *>(this->aperture->getVirtualAddress())" in aperture
assert "this->apertureLen = this->aperture->getLength();" in aperture

# Semantic witness only. The arrays stand for already owned physical pages.
# Legacy: temporary GTT0 remap exposes source/destination through aperture[0].
# Proposed: source's native CPU view and unchanged aperture[0x19000].
def valid_lri(dword):
    return (dword & 0x1F801000) == 0x11001000


def old_copy(source_page, slot_page):
    saved_pte0 = "dummy"
    pte0 = "source"
    stack = list(source_page[:96])
    pte0 = "slot"
    if not valid_lri(slot_page[1]) and valid_lri(stack[1]):
        slot_page[:96] = stack
    pte0 = saved_pte0
    return slot_page, pte0


def direct_copy(source_cpu_image, aperture_slot_page):
    pte0 = "dummy"
    stack = list(source_cpu_image[0x1000 // 4:0x1000 // 4 + 96])
    if not valid_lri(aperture_slot_page[1]) and valid_lri(stack[1]):
        aperture_slot_page[:96] = stack
    return aperture_slot_page, pte0


rng = random.Random(0xB366)
model_cases = 0
for source_valid in (False, True):
    for target_valid in (False, True):
        for _ in range(50):
            src = [rng.getrandbits(32) for _ in range(1024)]
            dst = [rng.getrandbits(32) for _ in range(1024)]
            src[1] = 0x11001005 if source_valid else 0x00FFFFFF
            dst[1] = 0x11001005 if target_valid else 0x00FFFFFF
            image = [0] * 1024 + src
            old, old_pte0 = old_copy(src, list(dst))
            new, new_pte0 = direct_copy(image, list(dst))
            assert old == new and old_pte0 == new_pte0 == "dummy"
            assert new[96:] == dst[96:]
            model_cases += 1
assert 0x19 * 4096 == 0x19000
assert 0x1000 + 96 * 4 == 0x1180
assert 0x19000 + 96 * 4 <= 0x1A000

# Export only relevant archived disassembly; exact bytes above bind the key
# observations to current images, not just to historical prose.
selected_names = {
    "__ZN20IGSharedMappedBuffer15initWithOptionsEP11IGAccelTaskmjj",
    "__ZN20IGSharedMappedBuffer4freeEv", "__ZNK20IGSharedMappedBuffer17getVirtualAddressEv",
    "__ZNK14IGMappedBuffer9getMemoryEv", "__ZNK14IGMappedBuffer19getMemoryDescriptorEv",
    "__ZN17IGHardwareContext15initWithOptionsEP11IGAccelTaskRK23IGHardwareContextParamsh",
    "__ZN17IGHardwareContext20restoreFromSafeImageEv", "__ZN17IGHardwareContext14updateRingTailEj",
    "__ZN16IOAccelSysMemory16lockForCPUAccessEP4taskj", "__ZN16IOAccelSysMemory18unlockForCPUAccessEP4task",
}
selected = []
for name in ("tgl-full.asm", "ioaccel-full.asm"):
    full = (AUDIT / "worker-pm-audit-20261031" / name).read_text()
    take = False
    for line in full.splitlines():
        if line and not line[0].isspace() and line.endswith(":") and not line[0].isdigit():
            take = line[:-1] in selected_names
        if take:
            selected.append(line)
(OUT / "native-cpu-layout.asm").write_text("\n".join(selected) + "\n")

result = {
    "passed": True, "input_source": str(source_path), "input_source_sha256": hashlib.sha256(source).hexdigest(),
    "native_images": [{"path": str(i.path), "uuid": i.uuid, "sha256": hashlib.sha256(i.data).hexdigest()} for i in (tgl, acc)],
    "checks": checks, "same_native_CPU_mapping_exists": True,
    "getMemory_is_CPU_pointer": False, "new_IOBufferMemoryDescriptor_required": False,
    "model_cases": model_cases, "model_scope": "same backing pages and stable PTEs assumed; no CPU/GPU/cache hardware modeled",
    "model_copy_and_unchanged_GGTT0_equivalent": True,
    "layout_and_semantic_route_implementable": True,
    "hardware_cache_visibility_verified": False, "native_target_slot19_is_universal": False,
    "actual_PM_readiness_verified": False, "installed_candidate": False, "power_actions": [], "EFI_writes": [],
    "primary_references": [
        {"url": "https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/gpu/drm/i915/i915_vma.c", "use": "GGTT aperture maps by byte offset; device must be awake; protocol reference only"},
        {"url": "https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/gpu/drm/i915/gt/intel_gt.c", "use": "aperture writes need ordering plus uncached read roundtrip; not macOS object-layout evidence"},
    ],
}
(OUT / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"passed": True, "exact_checks": len(checks), "address_translation_model_cases": model_cases,
                  "same_native_CPU_mapping_exists": True, "hardware_cache_visibility_verified": False}, ensure_ascii=False))
