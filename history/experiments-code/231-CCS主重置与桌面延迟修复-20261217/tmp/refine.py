from pathlib import Path
p=Path("source/ASUSSharedResetOrder.hpp")
s=p.read_text().replace('uint32_t ccsBank, rcsBank, ccsHws, image[32];','uint32_t ccsBank, rcsBank, ccsHws, exDid, image[32];')
s=s.replace('inline Stage finish(Stage s,uint32_t before,uint32_t after) {','''// The outer reset keeps the pre-write loss evidence even if a posting read
// succeeds. If HWS is still zero, take the original late path. Never select
// a different nonzero page or infer any completion from register readback.
inline bool restored(Stage s,uint32_t before,uint32_t after) {
    return wrote(s) && page(before) && after==before;
}
inline Stage finish(Stage s,uint32_t before,uint32_t after) {''')
p.write_text(s)
p=Path('source/kern_gen11.cpp')
s=p.read_text().replace('static uint64_t gRecCcsRcsStart=0;','''static uint64_t gRecCcsRcsStart=0, gRecCcsRcsStreamer=0;
static uint32_t gRecCcsRcsEpoch=0;''')
s=s.replace('static inline void xeRecObserveSibling(uint64_t serial, uint64_t start) {','static inline void xeRecObserveSibling(uint64_t serial, uint64_t start, uint64_t streamer) {')
s=s.replace('if (!serial || !xeRecTryPostWriter()) return;', 'if (!serial || !streamer || !xeRecTryPostWriter()) return;')
s=s.replace('gRecCcsRcsStart=start;', '''gRecCcsRcsStart=start;
        gRecCcsRcsStreamer=streamer;
        gRecCcsRcsEpoch=ASUSWakeEpochTrace::currentEpochValue();''')
s=s.replace('const uint64_t delta=nowNs>gRecCcsRcsStart ?', '''if (gRecCcsRcsStreamer!=reinterpret_cast<uint64_t>(that) ||
            gRecCcsRcsEpoch!=ASUSWakeEpochTrace::currentEpochValue() || nowNs<gRecCcsRcsStart) {
            __atomic_fetch_add(&gRecPostStale,1u,__ATOMIC_RELAXED);
            xeRecEndPostWriter();
            return;
        }
        const uint64_t delta=nowNs>gRecCcsRcsStart ?''')
s=s.replace('xeRecObserveSibling(postSerial,ASUSGpuResetDiag::nowNs());','xeRecObserveSibling(postSerial,ASUSGpuResetDiag::nowNs(),reinterpret_cast<uint64_t>(cs));')
s=s.replace('if (auto *w=gCcsOrderGate.current(reinterpret_cast<uint64_t>(current_thread()))) {','''auto *w=gCcsOrderGate.current(reinterpret_cast<uint64_t>(current_thread()));
        if (w) {''')
s=s.replace('        xeRecExFix(acc,mmio);','''        const auto applied=xeRecExFix(acc,mmio);
        if (w && w->stage==SharedOrder::Verified) w->exDid=applied;''')
s=s.replace('    ASUSGpuResetDiag::StreamerSnap c{},r{};', '''    const auto def=reinterpret_cast<uint32_t (*)(void *,uint32_t)>(gRecGetDef)(acc,0x2080u);
    if (def && def!=w.image[0]) return false;
    ASUSGpuResetDiag::StreamerSnap c{},r{};''')
s=s.replace('const auto stage=held ?', '''const auto earlyEx=held ? gCcsOrderGate.window.exDid : 0u;
    const auto stage=held ?''')
s=s.replace('uint32_t exDid = stage==SharedOrder::Verified ? 0u : xeRecExFix(acc, mmio);','uint32_t exDid = stage==SharedOrder::Verified ? earlyEx : xeRecExFix(acc, mmio);')
s=s.replace('const bool early=SharedOrder::wrote(order);','const bool early=SharedOrder::restored(order,snap[0],afterHws);')
s=s.replace('uint32_t sibHws=early ? 0u : afterHws;', 'const uint32_t sibHws=early ? 0u : afterHws;')
s=s.replace('if (!early && xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;', 'if (early ? (earlyEx & 0x100u) : xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;')
s=s.replace('if (held && own==1 && mask==2 && confirmedReset', 'if (held && own==1 && mask==2 && confirmedReset')
s=s.replace('const auto postKind=xeRecCurrentKind();','const auto postKind=xeRecCurrentKind();')
p.write_text(s)
