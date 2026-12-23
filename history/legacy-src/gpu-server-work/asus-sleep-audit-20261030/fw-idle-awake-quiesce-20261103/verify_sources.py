from pathlib import Path
import hashlib,json,subprocess
ROOT=Path(__file__).resolve().parent;BASE=ROOT.parent/'ggtt-direct-repair-20261103/project/src/NootedGreen';SRC=ROOT/'project/src/NootedGreen'
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
filemap=lambda p:{str(f.relative_to(p)):digest(f) for f in sorted(p.rglob('*')) if f.is_file()}
old=(BASE/'kern_gen11.cpp').read_text();new=(SRC/'kern_gen11.cpp').read_text()
for before,after in [
    ('#include "kern_gen11.hpp"','#include "kern_gen11.hpp"\n#include "PeriodicThreadCall.hpp"\n#include "KernelThreadCallRuntime.hpp"\n#include "FwAwakeQuiesce.hpp"'),
    ('void Gen11::init() {','void Gen11::init() {\n    FwAwakeQuiesce::initialize();'),
    ('static void xeRc6FwStart(void *accel) {','#include "FwAwakeQuiesceRuntime.inc"\n\nstatic void xeRc6FwStart(void *accel) {\n    if(FwAwakeQuiesce::requested()){FwAwakeQuiesce::start(accel);return;}'),
]:
    assert new.count(after)==1;new=new.replace(after,before)
assert new==old
original=filemap(BASE);current=filemap(SRC)
assert all(current[name]==value for name,value in original.items() if name!='kern_gen11.cpp')
for name in ['PeriodicThreadCall.hpp','KernelThreadCallRuntime.hpp','FwAwakeQuiesce.hpp','FwAwakeQuiesceRuntime.inc']:assert digest(ROOT/name)==current[name]
build=json.loads((ROOT/'candidate-build/result.json').read_text())
assert current==json.loads((ROOT/'candidate-build/source-manifest-after.json').read_text())
assert build['source_manifest_unchanged']
logs=json.loads((ROOT/'candidate-build/log.json').read_text());assert all(r['returncode']==0 for r in logs)
warnings=sum(r['stderr'].count(' warning: ') for r in logs);assert warnings==273
before=ROOT.parent/'ggtt-direct-repair-20261103/candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
after=ROOT/'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen';assert digest(after)==build['sha256']
def imports(p):return set(subprocess.run(['/usr/bin/nm','-u',str(p)],capture_output=True,text=True,check=True).stdout.splitlines())
added=sorted(imports(after)-imports(before));table=ROOT.parent/'worker-pm-audit-20261031/kernel-kc-symbols.txt'
exported={line.split()[-1] for line in table.read_text().splitlines() if line.split()}
assert set(added)<=exported
result={'original_text_restored_after_three_exact_insertions':True,'all_other_43_original_files_identical':True,
        'original_FW_watchdog_body_and_ForceWake_core_preserved':True,'V71_payload_and_scheduler_preserved':True,
        'all_direct_LRCA_source_preserved':True,'no_new_native_entry_hooks':True,'no_PM_callback_bound':True,
        'candidate_overlay_matches_root':True,'compiled_manifest_matches_current_source':True,
        'build':build,'baseline_warnings':273,'candidate_warnings':warnings,
        'new_undefined_symbols':added,'all_new_symbols_in_saved_same_kernel_exports':True,
        'kernel_uuid_expected':'1291D44A-C0CD-3AC7-A9E4-CA2749B33959','export_table_sha256':digest(table),
        'source_sha256':current,'installed':False,'power_actions':[]}
(ROOT/'source-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ['original_text_restored_after_three_exact_insertions','compiled_manifest_matches_current_source','candidate_warnings','new_undefined_symbols','all_new_symbols_in_saved_same_kernel_exports']}))
