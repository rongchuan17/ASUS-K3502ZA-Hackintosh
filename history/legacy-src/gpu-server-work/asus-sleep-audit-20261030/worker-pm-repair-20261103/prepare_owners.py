"""Apply timer ownership changes to the isolated review copy, never to EFI."""
from pathlib import Path
import difflib
import hashlib
import json
import shutil

HERE = Path(__file__).resolve().parent
CPP = HERE / 'project/src/NootedGreen/kern_gen11.cpp'
BASE = HERE.parent / 'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'
assert hashlib.sha256(BASE.read_bytes()).hexdigest() == '544f3c2229b8de74a92a956641252c9189f710076e08a0bb51bbaace63fbbce4'
if not CPP.exists():
    shutil.copytree(HERE.parent / 'worker-timer-lifecycle-20261102/integration', HERE / 'project')
before = CPP.read_text()
assert hashlib.sha256(CPP.read_bytes()).hexdigest() == '125dfb00432400646ef79fd968fa218e450eb832d69a124013dd896124aa7aad', 'review input drifted or already prepared'
assert 'static V71Timer gFwIdleTimer' not in before, 'refuse a second preparation'
for header in ('PeriodicThreadCall.hpp', 'KernelThreadCallRuntime.hpp'):
    shutil.copyfile(HERE / header, CPP.parent / header)
after = before


def replace(old, new):
    global after
    assert after.count(old) == 1, (old[:100], after.count(old))
    after = after.replace(old, new)


replace('static V71Timer gV71Timer{gV71Runtime};', '''static V71Timer gV71Timer{gV71Runtime};
static V71Timer gFwIdleTimer{gV71Runtime};
static V71Timer gFbtTimer{gV71Runtime};
// Ownership is connected; PM admission is deliberately NOT enabled here.
// The build remains a review artifact until the binding proof is complete.''')
replace('static thread_call_t gFwIdleTc = nullptr;', '// gFwIdleTimer owns the single ONCE call and accelerator retain.')
replace('static thread_call_t gFbtTc = nullptr;', '// gFbtTimer owns the single ONCE call and iGPU retain.')
replace('gFbtTc != nullptr, gFbtTries', 'gFbtTimer.state() != V71Timer::New && gFbtTimer.state() != V71Timer::Stopped, gFbtTries')
replace('if (!owner.enabled() || !NGreen::callback || !NGreen::callback->mmioValid()) return false;',
        'if (!owner.enabled()) return true; // paused admission is not terminal completion\n'
        '                        if (!NGreen::callback || !NGreen::callback->mmioValid()) return false;')

fbt_tail = '''\tif (gFbtTries < 6000 && gFbtTc) { // 50 ms x 6000 = 5 min
\t\tuint64_t deadline;
\t\tclock_interval_to_deadline(50, kMillisecondScale, &deadline);
\t\tthread_call_enter_delayed(gFbtTc, deadline);
\t}'''
replace(fbt_tail, '\t// The owner handles the original 50 ms retry and 6000-attempt limit.')
replace('''\t\t\tif (SolveRequestPlus::solveAll(patcher, index, crtcSolve, address, size) && gHwCrtcToTimingAddr && !gFbtTc) {
\t\t\t\tgFbtTc = thread_call_allocate(fbTimingsWorker, nullptr);
\t\t\t\tif (gFbtTc) {
\t\t\t\t\tuint64_t deadline;
\t\t\t\t\tclock_interval_to_deadline(50, kMillisecondScale, &deadline);
\t\t\t\t\tthread_call_enter_delayed(gFbtTc, deadline);
\t\t\t\t}
\t\t\t}''', '''\t\t\tif (SolveRequestPlus::solveAll(patcher, index, crtcSolve, address, size) && gHwCrtcToTimingAddr &&
                gFbtTimer.state() == V71Timer::New && NGreen::callback && NGreen::callback->iGPU) {
                const bool ready = gFbtTimer.initialize(NGreen::callback->iGPU,
                    [](void *, const V71Timer &) -> bool {
                        fbTimingsWorker(nullptr, nullptr);
                        return !gFbtDone && gFbtTries < 6000;
                    }, 50);
                if (ready) gFbtTimer.resume();
\t\t\t}''')

replace('''\tif (gFwIdleTc) {
\t\tuint64_t deadline = 0;
\t\tclock_interval_to_deadline(tick, kMillisecondScale, &deadline);
\t\tthread_call_enter_delayed(gFwIdleTc, deadline);
\t}''', '\t// gFwIdleTimer serializes callbacks and owns the original 100 ms rearm.')
replace('''\tif (gRc6FwOn != 1 || gFwIdleTc) return;
\tgFwAccel = accel;
\tgFwIdleTc = thread_call_allocate(xeFwIdleWorker, nullptr);
\tif (gFwIdleTc) {
\t\tuint64_t deadline = 0;
\t\tclock_interval_to_deadline(5000, kMillisecondScale, &deadline);  // start after the accelerator is up
\t\tthread_call_enter_delayed(gFwIdleTc, deadline);
\t}
\tSYSLOG("ngreen", "XE-RC6FW: watchdog %s (idle %u ms, drop %d)", gFwIdleTc ? "armed" : "FAILED", gRc6IdleMs, gRc6FwDrop);''', '''\tif (gRc6FwOn != 1 || gFwIdleTimer.state() != V71Timer::New || !accel) return;
\tgFwAccel = accel;
    const bool ready = gFwIdleTimer.initialize(accel,
        [](void *, const V71Timer &) -> bool {
            xeFwIdleWorker(nullptr, nullptr);
            return true;
        }, 100);
    const bool armed = ready && gFwIdleTimer.resume(5000);
\tSYSLOG("ngreen", "XE-RC6FW: owned watchdog %s (idle %u ms, drop %d)", armed ? "armed" : "FAILED", gRc6IdleMs, gRc6FwDrop);''')

# Hardware payloads remain unchanged. This is not PM-ready and has no installer.
CPP.write_text(after)
baseline = BASE.read_text()
(HERE / 'source.diff').write_text(''.join(difflib.unified_diff(
    baseline.splitlines(True), after.splitlines(True), fromfile='B366/kern_gen11.cpp',
    tofile='review/kern_gen11.cpp')))
result = {'baseline_cpp_sha256': hashlib.sha256(BASE.read_bytes()).hexdigest(),
          'review_cpp_sha256': hashlib.sha256(CPP.read_bytes()).hexdigest(),
          'owned_tasks': ['v71EmrEnforcer', 'xeFwIdleWorker', 'fbTimingsWorker'],
          'PM_binding_enabled': False, 'teardown_bound': False,
          'installable': False, 'installed': False, 'power_actions': [], 'EFI_writes': []}
(HERE / 'source-preparation.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result))
