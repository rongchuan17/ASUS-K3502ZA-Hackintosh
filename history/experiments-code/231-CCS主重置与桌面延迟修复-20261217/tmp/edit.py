from pathlib import Path
p=Path('source/kern_gen11.cpp')
s=p.read_text()
def change(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
change('static volatile uint32_t gRecCcsRestoreResult = 0, gRecCcsRestoreActions = 0;', '''static volatile uint32_t gRecCcsRestoreResult = 0, gRecCcsRestoreActions = 0;
static uint32_t gRecCcsOrder=0, gRecCcsRcsCb=0, gRecCcsRcsUs=0;
static uint64_t gRecCcsRcsStart=0;''')
change('static inline uint32_t xeRecCurrentKind() {','''// Kind 3 measures only the first unmodified RCS complete A2I after a
// CCS-owned sibling replay. It is not proof that the original CCS stamp retired.
static inline void xeRecObserveSibling(uint64_t serial, uint64_t start) {
    if (!serial || !xeRecTryPostWriter()) return;
    if (serial==__atomic_load_n(&gRecPostSerial,__ATOMIC_ACQUIRE)) {
        gRecCcsRcsStart=start;
        __atomic_store_n(&gRecCcsRcsUs,0u,__ATOMIC_RELAXED);
        __atomic_store_n(&gRecPostTicket,(serial<<2)|3u,__ATOMIC_RELEASE);
    }
    xeRecEndPostWriter();
}
static inline uint32_t xeRecCurrentKind() {''')
change('if (patched || type != 0x18u) {','''if (patched || type != 0x18u) {
        if ((ticket & 3u)==3u) return;''')
change('ASUSRcsResetWa::recordPostResetRcsCbComplete(gDiag801, nowNs);','''if (kind==3u) {
        const uint64_t delta=nowNs>gRecCcsRcsStart ? (nowNs-gRecCcsRcsStart)/1000u : 0u;
        __atomic_store_n(&gRecCcsRcsUs,delta>UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(delta),__ATOMIC_RELAXED);
        __atomic_fetch_add(&gRecCcsRcsCb,1u,__ATOMIC_RELAXED);
        xeRecEndPostWriter();
        return;
    }
    ASUSRcsResetWa::recordPostResetRcsCbComplete(gDiag801, nowNs);''')
change('pub32("xe-rec-801-post-cb-pending", xeRecCurrentKind());','''const auto postKind=xeRecCurrentKind();
            pub32("xe-rec-801-post-cb-pending", postKind==3u ? 0u : postKind);
            pub32("xe-ccs2-order",__atomic_load_n(&gRecCcsOrder,__ATOMIC_RELAXED));
            pub32("xe-ccs2-rcs-pending",postKind==3u ? 1u : 0u);
            pub32("xe-ccs2-rcs-complete",__atomic_load_n(&gRecCcsRcsCb,__ATOMIC_RELAXED));
            pub32("xe-ccs2-rcs-us",__atomic_load_n(&gRecCcsRcsUs,__ATOMIC_RELAXED));''')
change('// IGScheduler5::processGPUReset is called by resetGraphicsEngine', '''#include "ASUSSharedResetOrder.hpp"
namespace SharedOrder = ASUSSharedResetOrder;
static SharedOrder::Gate gCcsOrderGate{};
static bool xeRecRcsLayout(uint8_t *data,uint64_t n) {
    return data && SharedOrder::layout(n,[&](unsigned i){return xeRecReg(data,i);},
        [&](unsigned i){return data[i*0x24+8];});
}
static bool xeRecOrderCheck(const SharedOrder::Window &w, void *acc,volatile uint8_t *mmio) {
    if (!acc || !mmio || reinterpret_cast<uint64_t>(acc)!=w.acc ||
        reinterpret_cast<uint64_t>(mmio)!=w.mmio || !gAsusBcsNofaultCopy) return false;
    uint64_t n=0, sched=0, vt=0, proc=0, parent=0, base=0;
    uint8_t *data=nullptr;
    uint8_t paused=0, a=0, b=0;
    // 3900a, 39030, 3ad78. Both streamers must still be paused.
    using ASUSUiTimeoutDiag::read;
    if (!xeRecList(0,n,data) || reinterpret_cast<uint64_t>(data)!=w.list ||
        !xeRecRcsLayout(data,n) || !read(w.acc,0x1250,sched) || sched!=w.scheduler ||
        !read(w.acc,0x1240,base) || base!=w.mmio ||
        !read(sched,0x10,parent) || parent!=w.acc ||
        !read(sched,0,vt) || !vt || !read(vt,0x190,proc) || proc!=gRecS5Proc ||
        !read(sched,0xa88,paused) || paused!=1 ||
        !read(w.ccs,0x1c00,a) || a!=1 || !read(w.rcs,0x1c00,b) || b!=1) return false;
    ASUSGpuResetDiag::StreamerSnap c{},r{};
    ASUSGpuResetDiag::snapStreamer(acc,1,c);
    ASUSGpuResetDiag::snapStreamer(acc,0,r);
    return SharedOrder::unchanged(c,w.ccs,w.ccsBank,w.ccsItem) &&
        SharedOrder::unchanged(r,w.rcs,w.rcsBank,w.rcsItem);
}
// IGScheduler5::processGPUReset is called by resetGraphicsEngine''')
change('if (type <= 1u && gRecPendAcc && gRecPendMmio) xeRecExFix(gRecPendAcc, gRecPendMmio);','''auto *acc=gRecPendAcc;
    auto *mmio=gRecPendMmio;
    if (type<=1u && acc && mmio) {
        if (auto *w=gCcsOrderGate.current(reinterpret_cast<uint64_t>(current_thread()))) {
            SharedOrder::beforeReplay(*w,type,reinterpret_cast<uint64_t>(sched),reinterpret_cast<uint64_t>(ctx),
                [&](){return xeRecOrderCheck(*w,acc,mmio);},
                [&](uint32_t reg){return xeRecRd(mmio,reg);},
                [&](){return xeRecWriteList(acc,mmio,reinterpret_cast<uint8_t *>(w->list),32,w->image);});
        }
        xeRecExFix(acc,mmio);
    }''')
change('const uint64_t postSerial = (own == 0 && !kick) ? xeRecStartObservation() : 0ull;', 'const uint64_t postSerial = !kick ? xeRecStartObservation() : 0ull;')
change('gRecPendAcc = acc; gRecPendMmio = mmio;', '''// At +0x190 the native CCS list is already installed, but no replay has
    // yet started. Move the existing RCS list there only for the observed pair.
    const auto threadKey=reinterpret_cast<uint64_t>(current_thread());
    const bool held=gCcsOrderGate.enter(threadKey);
    if (held && own==1 && mask==2 && confirmedReset && gRecExOn==1 && gRecWaReapplyOn==1 &&
        gAsusBcsNofaultCopy && on==4 && xeRecRcsLayout(sd,sn)) {
        auto &w=gCcsOrderGate.window;
        w.acc=reinterpret_cast<uint64_t>(acc);
        w.mmio=reinterpret_cast<uint64_t>(mmio);
        w.ctx=reinterpret_cast<uint64_t>(ctx);
        w.list=reinterpret_cast<uint64_t>(sd);
        if (ASUSUiTimeoutDiag::read(w.acc,0x1250,w.scheduler))
            SharedOrder::prepare(w,diagRec.ownBefore,diagRec.sibBefore,osnap[0],snap);
    } else if (!held) {
        if (auto *outer=gCcsOrderGate.current(threadKey))
            if (outer->stage==SharedOrder::Armed) outer->stage=SharedOrder::Rejected;
    }
    gRecPendAcc = acc; gRecPendMmio = mmio;''')
change('uint32_t exDid = xeRecExFix(acc, mmio);   // no-op if xeRecProc already did it','''const auto stage=held ? gCcsOrderGate.leave(threadKey) : SharedOrder::Legacy;
    // Successful early preparation already applied the shared WAs. Avoid
    // programming the same shared registers after the active CCS ELSP.
    uint32_t exDid = stage==SharedOrder::Verified ? 0u : xeRecExFix(acc, mmio);''')
change('uint32_t sibHws = xeRecRd(mmio, xeRecReg(sd, 0));','''const uint32_t afterHws=xeRecRd(mmio,xeRecReg(sd,0));
    const auto order=SharedOrder::finish(stage,snap[0],afterHws);
    const bool early=SharedOrder::wrote(order);
    // Preserve the zero actually observed before the early write. A good
    // readback must never suppress the single existing RCS replay.
    uint32_t sibHws=early ? 0u : afterHws;
    diagRec.pad=static_cast<uint32_t>(order);
    if (own==1) __atomic_store_n(&gRecCcsOrder,diagRec.pad,__ATOMIC_RELAXED);''')
change('const auto hws = xeRecWriteList(acc, mmio, sd, sn, snap);','''const auto hws = early ? XeRecReadback{snap[0],afterHws} : xeRecWriteList(acc, mmio, sd, sn, snap);''')
change('''// Re-apply ADL-P render WAs again after xeRecWriteList (in case sib==RCS overwrote 0x2050 back to 0x10)
		if (xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;''','''// 0x20ec and 0x2580 are part of the RCS table. In the early case
        // the existing scheduler hook has already reapplied the WAs after it.
        if (!early && xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;''')
change('gRecSibReplays++; did |= 4;', '''gRecSibReplays++; did |= 4;
            if (own==1 && confirmedReset)
                xeRecObserveSibling(postSerial,ASUSGpuResetDiag::nowNs());''')
p.write_text(s)
p=Path('source/ASUSUiTimeoutInstall.hpp')
p.write_text(p.read_text().replace('ui-timeout-v9bf3-ccs1','ui-timeout-v9bf3-ccs2'))
