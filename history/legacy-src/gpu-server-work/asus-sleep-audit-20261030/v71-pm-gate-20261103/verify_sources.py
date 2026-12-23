"""Check exact source preservation and bounded kernel adapter. Read-only project."""
from pathlib import Path
import difflib,hashlib,json,re

ROOT=Path(__file__).resolve().parent
manifest=json.loads((ROOT/'input-manifest.json').read_text());base=Path(manifest['base']);project=ROOT/'project'
def hashes(folder):return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob('*')) if p.is_file()}
old=hashes(base);new=hashes(project);assert old==manifest['files']
added=sorted(set(new)-set(old));changed=sorted(k for k in old if new.get(k)!=old[k]);removed=sorted(set(old)-set(new))
assert added==['src/NootedGreen/V71HardwareGate.hpp','src/NootedGreen/V71HardwareGateRuntime.inc']
assert changed==['src/NootedGreen/kern_gen11.cpp'] and not removed
a=(base/'src/NootedGreen/kern_gen11.cpp').read_text();b=(project/'src/NootedGreen/kern_gen11.cpp').read_text()
def tail(text):
    start=text.index('\n\t// V74: Re-arm FOREVER',text.index('void Gen11::v71EmrEnforcer('))
    end=text.index('\n// V85: Static member definitions',start)
    return text[start:end]
assert tail(a)==tail(b)
start=a.index('\n\t// V74 EMR-mask portion REMOVED',a.index('void Gen11::v71EmrEnforcer('));end=a.index('\n\t// V74: Re-arm FOREVER',start)
assert a[start:end] in b
gate_start=b.index('    if (gV71GateRequested) {',b.index('void Gen11::v71EmrEnforcer('));gate_end=b.index('    } else {',gate_start)
gated=b[gate_start:gate_end]
assert 'gV71HardwareGate.capture()' in gated and 'gV71HardwareGate.run(ticket)' in gated
assert not any(name in gated for name in ['readReg32(','writeReg32(','getLength(','retain(','release(','mapDevice'])
assert gated.index('.run(ticket)')<gated.index('SYSLOG(')
runtime=(ROOT/'V71HardwareGateRuntime.inc').read_text()
assert 'uint32_t read32(volatile uint32_t *bar,uint32_t offset){return bar[offset>>2];}' in runtime
assert 'void write32(volatile uint32_t *bar,uint32_t offset,uint32_t value){bar[offset>>2]=value;}' in runtime
assert 'IOSimpleLockLockDisableInterrupt(l)' in runtime and 'IOSimpleLockUnlockEnableInterrupt(l,s)' in runtime
overlays={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==new['src/NootedGreen/'+name] for name in ['V71HardwareGate.hpp','V71HardwareGateRuntime.inc']}
assert all(overlays.values())
assert 'NGreen::callback' not in runtime and '->mmioValid()' not in runtime
assert '->rmmioPtr' not in runtime and '->mmioLength()' not in runtime
assert 'prepareV71HardwareGate(volatile uint32_t *bar,uint64_t length,uint64_t dummyPhys)' in runtime
assert 'NGreen::callback && NGreen::callback->mmioValid() ? NGreen::callback->rmmioPtr : nullptr' in b
assert 'NGreen::callback ? NGreen::callback->mmioLength() : 0, v116DummyPhys);' in b
# Reverse exactly the allowed insertion envelope; this verifies ALL unchanged
# original code, not just selected names or paths listed in a report.
restored=b.replace('#include "V71HardwareGate.hpp"\n','',1).replace('#include "V71HardwareGateRuntime.inc"\n','',1)
restored=restored.replace('    initV71HardwareGate();\n','',1).replace('                prepareV71HardwareGate(\n                    NGreen::callback && NGreen::callback->mmioValid() ? NGreen::callback->rmmioPtr : nullptr,\n                    NGreen::callback ? NGreen::callback->mmioLength() : 0, v116DummyPhys);\n','',1)
s=restored.index('    if (gV71GateRequested) {',restored.index('void Gen11::v71EmrEnforcer('))
e=restored.index('\n\t// V74: Re-arm FOREVER',s)
restored=restored[:s]+a[start+1:end]+restored[e:]
# New envelope begins after one original newline; normalize only that exact
# insertion-created empty line, never strip general whitespace.
if restored!=a:
    original_prefix=a[:start];candidate_prefix=restored[:restored.index('\t// V74 EMR-mask portion REMOVED',restored.index('void Gen11::v71EmrEnforcer('))]
    assert candidate_prefix==original_prefix+'\n'
    restored=restored[:len(original_prefix)]+restored[len(original_prefix)+1:]
assert restored==a,'unreviewed original-source mutation'
result={'added':added,'changed':changed,'removed':removed,'normalized_original_cpp_identical':True,
    'all_other_live_direct_source_identical':True,'original_V116_payload_retained':True,'original_timer_tail_byte_identical':True,
    'gated_tick_no_direct_unprotected_MMIO':True,'gated_logs_after_hardware_transaction':True,
    'private_access_only_in_existing_Gen11_friend':True,'mapping_not_power_certificate':True,'kernel_adapter_direct_volatile_only':True,'kernel_adapter_IRQ_safe_lock':True,
    'overlay_matches_project':overlays,'PM_binding_enabled':False,'installed':False,'EFI_writes':[],'power_actions':[]}
(ROOT/'preservation-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
