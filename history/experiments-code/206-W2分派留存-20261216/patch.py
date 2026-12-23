from pathlib import Path
src=next(Path('..').glob('199-*/候选/w2'))
out=Path('候选/b6')
def edit(f,*pairs):
 s=(src/f).read_text()
 for a,b in pairs:
  assert s.count(a)==1,(a,s.count(a))
  s=s.replace(a,b)
 (out/f).write_text(s)
(out/'build.py').write_text((src/'build.py').read_text().replace('W1Q8W2','W1Q8W2B6'))
edit('source/ASUSUiTimeoutInstall.hpp',('    if (auto *ccs=OSData::','''    if (auto *b6=OSData::withBytesNoCopy(&AsusB6::buffer,sizeof(AsusB6::buffer))) {
        if(root->setProperty("asus-bcs-dispatch-v1",b6))__atomic_store_n(&AsusB6::enabled,1u,__ATOMIC_RELEASE);
        b6->release();
    }
    if (auto *ccs=OSData::'''))
edit('source/kern_gen11.cpp',('#include "ASUSUiTimeoutInstall.hpp"','#include "AsusB6.hpp"\n#include "ASUSUiTimeoutInstall.hpp"'),
 ('q6-q7-w1-q8-w2"','q6-q7-w1-q8-w2-b6"'),
 ('    ASUSBcsVisibility::Probe probe{};', '    AsusB6::expire(that);\n    ASUSBcsVisibility::Probe probe{};'),
 ('        asusWakeSourceEvent(5080,','        AsusB6::arm(that,out,probe,token,AsusB6::Reader{},ASUSUiTimeoutDiag::now);\n        asusWakeSourceEvent(5080,'),
 ('static void xeCsbA2I(void *that, const uint32_t *e) {','''static void xeCsbA2I(void *that, const uint32_t *e) {
    auto *observed=AsusB6::claim(that,e,ASUSUiTimeoutDiag::now);
    auto doneB6=[&](AsusB6::Outcome why){
        if(observed)AsusB6::finish(observed,why,AsusB6::Reader{},ASUSUiTimeoutDiag::now);
    };'''),
 ("\t\t\treturn;\n\t\t}\n\t\tif (xeCsbEventoInvalido(that, e, false, 'CSBY', true)) return;", """            doneB6(AsusB6::Refused);
            return;
        }
        if(observed)observed->resynced=1;
        if (xeCsbEventoInvalido(that, e, false, 'CSBY', true)) {doneB6(AsusB6::RecheckFailed);return;}"""),
 ('    q4.extend(phase.engine,phase.last,phase.enter,phase.complete);\n\t\t\txeGtRecordA2I(that);','    q4.extend(phase.engine,phase.last,phase.enter,phase.complete);\n            doneB6(AsusB6::PatchedWait);\n\t\t\txeGtRecordA2I(that);'),
 ('    q4.extend(phase.engine,phase.last,phase.enter,phase.complete);\n\txeGtRecordA2I(that);','    q4.extend(phase.engine,phase.last,phase.enter,phase.complete);\n    doneB6(AsusB6::NativeReturned);\n\txeGtRecordA2I(that);'))
