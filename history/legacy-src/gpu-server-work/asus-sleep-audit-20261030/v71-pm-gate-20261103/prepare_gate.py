"""Overlay V71 payload gate onto frozen, live-tested direct source. No install."""
from pathlib import Path
import difflib,hashlib,json,shutil

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT/'project';SRC=PROJECT/'src/NootedGreen'
original=json.loads((ROOT/'input-manifest.json').read_text())
def hashes(p):return {str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.rglob('*')) if f.is_file()}
assert hashes(PROJECT)==original['files'],'source drift or already prepared'
cpp=SRC/'kern_gen11.cpp';old=cpp.read_text();new=old
def replace(a,b):
    global new
    assert new.count(a)==1,(a[:100],new.count(a));new=new.replace(a,b)
replace('#include "kern_gen11.hpp"\n','#include "kern_gen11.hpp"\n#include "V71HardwareGate.hpp"\n')
replace('#include "kern_green.hpp"\n','#include "kern_green.hpp"\n#include "V71HardwareGateRuntime.inc"\n')
replace('    initDirectLrca();','    initDirectLrca();\n    initV71HardwareGate();')
replace('\t\t\t\tauto *emrSvc = static_cast<IOService *>(that);\n\t\t\t\temrSvc->retain();',
        '\t\t\t\tauto *emrSvc = static_cast<IOService *>(that);\n                prepareV71HardwareGate(\n                    NGreen::callback && NGreen::callback->mmioValid() ? NGreen::callback->rmmioPtr : nullptr,\n                    NGreen::callback ? NGreen::callback->mmioLength() : 0, v116DummyPhys);\n\t\t\t\temrSvc->retain();')
start=new.index('\n\t// V74 EMR-mask portion REMOVED',new.index('void Gen11::v71EmrEnforcer('))
end=new.index('\n\t// V74: Re-arm FOREVER',start)
original_payload=new[start:end]
gated='''
    if (gV71GateRequested) {
        // Capture before any payload: close/reopen retires this ticket. The
        // gate itself owns the prepared raw BAR metadata; no virtual lookup,
        // map, object refcount, logger or native callback occurs under its lock.
        const auto ticket=gV71HardwareGate.capture();
        const auto report=gV71HardwareGate.run(ticket);
        if (report.outcome==V71HardwareGate<V71GateRuntime>::Executed) {
            static int gateQuiet=-1;
            if(gateQuiet<0)gateQuiet=checkKernelArgument("-ngreenxefix")?1:0;
            if(!gateQuiet && (v71Count<=3 || (report.error!=0 && v71Count<=50) ||
                ((report.emrRcs!=0xffffffffU || report.emrBcs!=0xffffffffU) && v71Count<=50))) {
                SYSLOG("ngreen","V74Ep[%d]: EMR_RCS=0x%x EMR_BCS=0x%x ERR=0x%x (gated read-only)",
                    v71Count,report.emrRcs,report.emrBcs,report.error);
            }
            if(report.repaired && v71Count<=10) {
                SYSLOG("ngreen","V116E[%d]: GGTT[0] restored (was 0x%x → 0x%x)",
                    v71Count,report.priorLow,report.wantLow);
            }
        }
    } else {
'''+original_payload+'''
    }
'''
new=new[:start]+gated+new[end:]
cpp.write_text(new)
for name in ['V71HardwareGate.hpp','V71HardwareGateRuntime.inc']:shutil.copyfile(ROOT/name,SRC/name)
(ROOT/'source.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='live-direct/kern_gen11.cpp',tofile='v71-gated/kern_gen11.cpp')))
summary={'base':original['base'],'opt_in':'-ngreenasusv71gate','only_original_file_changed':'src/NootedGreen/kern_gen11.cpp',
    'original_payload_retained_in_disabled_branch':original_payload in new,'original_timer_tail_unchanged':True,
    'PM_binding_enabled':False,'installed':False,'installable':False,'EFI_writes':[],'power_actions':[],
    'project_sha256':hashes(PROJECT)}
(ROOT/'source-preparation.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k!='project_sha256'}))
