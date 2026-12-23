"""Build the second v9be source separately. Do not modify the first binary."""
from pathlib import Path
import shutil,difflib
o=Path(__file__).resolve().parents[1];base=o/'候选/kernel-v9be'
dst=o/'候选/kernel-v9be2'
bc=next((o.parent/'07-增量诊断').glob('20261214-v9bc-审计*/kernel-v9bc'))
dst.mkdir()
shutil.copytree(base/'source',dst/'source')
tag='v9be2-rcs-bounded-restore'
def replace(s,x,y):
 if s.count(x)!=1:raise ValueError(x)
 return s.replace(x,y)
for n in ('build.py','verify_v9be_host.py'):
 s=(base/n).read_text().replace('v9be-rr1-fwstat-bounded',tag).replace('V9beFlow','V9be2Flow')
 (dst/n).write_text(s)
p=dst/'source/ASUSRcsPriSched.hpp';s=p.read_text()
s=replace(s,'template <typename CallOrigFn>', '''// Counts only observations on channels already visited by the native selector.
// No walk over other channel pointers for telemetry.
struct QueueSamples {
    uint32_t emptyProbes, nonemptyCalls, multipleQueued, noProgress, advancedPastSnapshot;
};
template <typename CallOrigFn>''')
s=replace(s,'uint32_t *rcsEl1Seen) {','uint32_t *rcsEl1Seen, QueueSamples *samples = nullptr) {')
s=replace(s,'uint64_t origBit4Map[8] = {};','uint64_t clearCount = 0;')
s=replace(s,'// If only 0x8-skipped', '''if (samples) ++samples->emptyProbes;
                // If only 0x8-skipped''')
i=s.index('// Snapshot original bit 0x4');j=s.index('*firstFlags |= 0x4u;',i)
s=s[:i]+'''// Within one coalesced run, native 0x4 propagation is monotonic.
                // Stop before the first genuine fence. Skipped records never propagate.
                clearCount = 1;
                const uint64_t available = (tail - firstIdx) & kChanRingMask;
                for (; clearCount < available; ++clearCount) {
                    const uint64_t pos = (firstIdx + clearCount) & kChanRingMask;
                    const auto sf = *reinterpret_cast<const uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff);
                    if ((sf & 0xcu) == 0x4u) break;
                }
                '''+s[j:]
i=s.index('const uint64_t r = callOrig();',s.index('uint64_t hidden[kPriTiers]'))
j=s.index('for (int q = 0;',i)
s=s[:i]+'''if (samples) {
                ++samples->nonemptyCalls;
                if (((tail - firstIdx) & kChanRingMask) > 1u) ++samples->multipleQueued;
            }
            const uint64_t r = callOrig();
            if (armedBit4) {
                const uint64_t newHead = *reinterpret_cast<const uint64_t *>(ch + kChanHeadOff) & kChanRingMask;
                const uint64_t advanced = (newHead - origHead) & kChanRingMask;
                const uint64_t prefix = (firstIdx - origHead) & kChanRingMask;
                // If native returns before consuming the skipped prefix, iterating
                // from firstIdx to newHead would walk the wrong side of the ring.
                // Restore our own bit even when nothing was dequeued.
                const uint64_t used = advanced > prefix ? advanced - prefix : 0;
                if (samples && !used) ++samples->noProgress;
                if (samples && advanced > ((tail - origHead) & kChanRingMask))
                    ++samples->advancedPastSnapshot;
                *firstFlags &= ~0x4u;
                // Never clear a flag in an unsnapshotted concurrent append.
                for (uint64_t off = 1; off < used && off < clearCount; ++off) {
                    const uint64_t pos = (firstIdx + off) & kChanRingMask;
                    auto *fp = reinterpret_cast<uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff);
                    if (!(*fp & 0x8u)) *fp &= ~0x4u;
                }
            }

            '''+s[j:]
s=replace(s,'*tierMasks[q] &= ~hidden[q];','if (hidden[q]) *tierMasks[q] &= ~hidden[q];')
s=replace(s,'*tierMasks[q] |= hidden[q];','if (hidden[q]) *tierMasks[q] |= hidden[q];')
p.write_text(s)
p=dst/'source/kern_gen11.cpp';s=replace(p.read_text(),'v9be-rr1-fwstat-bounded',tag)
s=replace(s,'uint32_t gXeRcsEl1Seen = 0;', '''uint32_t gXeRcsEl1Seen = 0;
static ASUSRcsPriSched::QueueSamples gXeQueueTotals{};
static uint32_t gXeBcsDeferOnly = 0;''')
s=replace(s,'return ASUSRcsPriSched::evalRcsWorkQueuesSingleEl(','''ASUSRcsPriSched::QueueSamples obs{};
        const uint64_t result = ASUSRcsPriSched::evalRcsWorkQueuesSingleEl(''')
keys={'emptyProbes':'empty-probes','nonemptyCalls':'nonempty-calls','multipleQueued':'multi-record','noProgress':'no-progress','advancedPastSnapshot':'past-tail'}
s=replace(s,'&gXeRcsEl1Seen);','&gXeRcsEl1Seen, &obs);\n'+''.join(f'        if (obs.{k}) __atomic_fetch_add(&gXeQueueTotals.{k},obs.{k},__ATOMIC_RELAXED);\n' for k in keys)+'        return result;')
s=replace(s,'__atomic_fetch_add(&gXeAsyncDeferN, 1, __ATOMIC_RELAXED);','''__atomic_fetch_add(&gXeAsyncDeferN, 1, __ATOMIC_RELAXED);
                    if (eng == 2) __atomic_fetch_add(&gXeBcsDeferOnly, 1u, __ATOMIC_RELAXED);''')
s=replace(s,'pub32("xe-rcs-el1-seen",',''.join(f'pub32("xe-rcs-q-{v}", __atomic_load_n(&gXeQueueTotals.{k},__ATOMIC_RELAXED));\n            ' for k,v in keys.items())+'pub32("xe-bcs-defer-only", __atomic_load_n(&gXeBcsDeferOnly,__ATOMIC_RELAXED));\n            pub32("xe-rcs-el1-seen",')
p.write_text(s)
with (dst/'v9bc-to-v9be2.diff').open('x') as out:
 for n in ['build.py']+['source/'+x for x in ['ASUSRcsPriSched.hpp','ASUSBcsTrace.hpp','ASUSBcsImageTrace.hpp','kern_gen11.cpp']]:
  out.writelines(difflib.unified_diff((bc/n).read_text().splitlines(True),(dst/n).read_text().splitlines(True),fromfile='a/'+n,tofile='b/'+n))
