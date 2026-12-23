#pragma once
class KernelPatcher;
namespace FwIdlePm {
void initialize();
void installIoAccel(KernelPatcher &,size_t,mach_vm_address_t,size_t);
void installGraphics(KernelPatcher &,size_t,mach_vm_address_t,size_t);
bool requested();
void bind(void *);
void start(void *,volatile uint32_t *,uint64_t);
}
