#include "HardwareAdmission.hpp"
#include "KernelHardwareAdmissionRuntime.hpp"
static KernelHardwareAdmissionRuntime rt;
static HardwareAdmission<KernelHardwareAdmissionRuntime> gate(rt);
bool compileOnly(){gate.initialize();gate.open(gate.initialTicket());{auto lease=gate.tryEnter();if(lease)lease.cancelled();}auto t=gate.beginClose();return gate.drain(t);}
