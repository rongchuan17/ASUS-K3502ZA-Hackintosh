from pathlib import Path
p=Path('source/kern_gen11.cpp')
s=p.read_text().replace('#include "ASUSSharedResetOrder.hpp"','#include "ASUSSharedResetOrder.hpp"\n#include "ASUSCcsReplayOrigin.hpp"\nnamespace ReplayOrigin = ASUSCcsReplayOrigin;')
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
sub('\t// At +0x190 the native CCS list', '''    ReplayOrigin::Sample origin{};
    const auto originRead=[](uint64_t p,uint64_t off,auto &v){return ASUSUiTimeoutDiag::read(p,off,v);};
    const auto addr=reinterpret_cast<uint64_t>(acc);
    const auto &initial=diagRec.sibBefore;
    const bool captured=own==0 && confirmedReset && SharedOrder::active(initial) &&
        __atomic_load_n(&ASUSGpuResetDiag::buffer.next,__ATOMIC_RELAXED)<8 &&
        ReplayOrigin::sample(addr,initial,initial.currentBank,originRead,origin);
    // At +0x190 the native CCS list''')
sub('const auto preSib = xeRecCapturePreReset(acc, static_cast<uint32_t>(sib));','''const auto preSib = xeRecCapturePreReset(acc, static_cast<uint32_t>(sib));
            if (captured && ccsReadback==ASUSCcsRestoreCheck::Match) {
                ReplayOrigin::encode(diagRec,origin);
                diagRec.flags |= ReplayOrigin::compare(addr,initial,diagRec.sibAfterOrig,origin,false,originRead);
            }''')
sub('ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)sib, diagRec.sibAfterReplay);','''ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)sib, diagRec.sibAfterReplay);
            if (diagRec.flags & ReplayOrigin::BeforeReplay)
                diagRec.flags |= ReplayOrigin::compare(addr,initial,diagRec.sibAfterReplay,origin,true,originRead);''')
sub('diagRec.flags = (ret','diagRec.flags |= (ret')
p.write_text(s)
p=Path('source/ASUSUiTimeoutInstall.hpp')
p.write_text(p.read_text().replace('v9bf3-ccs2','v9bf3-ccs4'))
p=Path('tests/ccs.cpp')
p.write_text(p.read_text().replace('    m.stamps[31]=','''    put(m.machine,0x90,31u);put(m.machine,0x94,2u);
    put(m.machine,0x98,uint64_t(m.machine+0x600));put(m.machine,0x600+4*31,2u);
    m.stamps[31]='''))
