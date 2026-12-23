from pathlib import Path
root=Path(__file__).resolve().parents[1]
d=root/'候选/kernel-v9bf2-csb1/source'
p=d/'kern_gen11.cpp'
s=p.read_text()
def sub(old,new):
 global s
 assert s.count(old)==1,old
 s=s.replace(old,new)
sub('#include "ASUSCsbSemWaitFix.hpp"','#include "ASUSCsbSemWaitFix.hpp"\n#include "ASUSRcsCsbSettle.hpp"\n#include "ASUSRcsPeer.hpp"')
sub('v9bf2-full-audit-opt','v9bf2-csb1-hws-settle')
sub('uint32_t idx = idxp ? *idxp : 0xff, lo = 0, hi = 0;', '''uint32_t idx = idxp ? *idxp : 0xff, lo = 0, hi = 0;
    ASUSRcsCsbSettle::Probe probe{};
    uint8_t *hwsPage=nullptr;''')
sub('if (b68) raw = b68 + 0x40 + idx * 8;', 'if (b68) { hwsPage=b68; raw = b68 + 0x40 + idx * 8; }')
sub('uint64_t r = FunctionCast(xeCsbDetail, gOrgCsbDetail)(that, out, idxp);','''// Allow only the observed plain RCS completion to settle before native
    // decode. Never poll MMIO, replay the callback, edit the ID, or move HEAD.
    if (hwsPage && out && ASUSRcsCsbSettle::candidate(lo,hi) &&
        !(reinterpret_cast<uintptr_t>(hwsPage)&3u)) {
        auto *desc=*reinterpret_cast<uint8_t **>(cs+0x28);
        if (desc && desc[0]==0u) {
            probe=ASUSRcsCsbSettle::inspect(0u,true,idx,lo,hi,
                [hwsPage](uint32_t offset) {
                    return *reinterpret_cast<const volatile uint32_t *>(hwsPage+offset);
                },
                [](uint32_t us){ IODelay(us); ASUSCsbSemWaitFix::readFence(); });
        }
    }
    uint64_t r = FunctionCast(xeCsbDetail, gOrgCsbDetail)(that, out, idxp);
    if (__builtin_expect(probe.result!=0u,0)) {
        ASUSRcsCsbSettle::record(probe,out);
        asusWakeSourceEvent(5072,0,idx,probe.incoming,probe.reported,(probe.result<<16)|probe.polls);
    }''')
sub("if (!xeCsbResync(that, e)) {","""if (!xeCsbResync(that, e)) {""")
anchor='''if (traceDesc && traceDesc[0] == 2u) {
					__atomic_store_n(&gAsusBcsCsbFrozen, true, __ATOMIC_RELEASE);'''
sub(anchor,'''if (traceDesc && traceDesc[0]==0u && e) {
                    ASUSRcsCsbSettle::bump(ASUSRcsCsbSettle::stats.rejected);
                    asusWakeSourceEvent(5073,0,*reinterpret_cast<uint32_t *>(cs+0x50),
                                        (e[1]>>5)&2047u,e[0]);
                }
                '''+anchor)
anchor='pub32("xe-csb-sem-fix-on",'
sub(anchor,''.join('pub32("xe-rcs-csb1-'+key+'",__atomic_load_n(&ASUSRcsCsbSettle::stats.'+key+',__ATOMIC_RELAXED));\n\t\t\t' for key in 'attempted matched unchanged moved decoded rejected'.split())+anchor)
p.write_text(s)
p=d/'ASUSUiTimeoutDiag.hpp'
s=p.read_text()
anchor='if (cross) ASUSCrossWait::observe(cross->before,rec->before,schedulerVtable,reader);'
sub(anchor,anchor+'''
    auto *peer=cross?ASUSRcsPeer::begin(rec->index,entrySnap.entryEpoch):nullptr;
    if (peer) ASUSRcsPeer::observe(peer->before,rec->before,cross->before.lanes[1],reader);''')
anchor='ASUSCrossWait::observe(cross->after,rec->after,schedulerVtable,reader);'
sub(anchor,anchor+'''
        if (peer) {
            ASUSRcsPeer::observe(peer->after,rec->after,cross->after.lanes[1],reader);
            ASUSRcsPeer::finish(*peer,ASUSWakeEpochTrace::currentEpochValue());
        }''')
p.write_text(s)
p=d/'ASUSUiTimeoutInstall.hpp'
s=p.read_text()
anchor='if (auto *sdata=OSData::withBytesNoCopy(&strandedDiag,sizeof(strandedDiag))) {'
sub(anchor,'''if (auto *peer=OSData::withBytesNoCopy(&ASUSRcsPeer::buffer,sizeof(ASUSRcsPeer::buffer))) {
        ASUSRcsPeer::enabled=root->setProperty("asus-rcs-peer-v1",peer);
        peer->release();
    }
    '''+anchor)
p.write_text(s)
