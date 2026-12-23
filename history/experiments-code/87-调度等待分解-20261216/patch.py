from pathlib import Path
src=next(Path('..').glob('82-*/候选/ctx2'))
out=Path('候选/q1')
(out/'build.py').write_text((src/'build.py').read_text().replace('Bcs5Ctx2','Bcs5Ctx2Q1'))
(out/'source/AsusQ1.hpp').write_bytes(Path('AsusQ1.hpp').read_bytes())
def add(s,anchor,new):
 assert s.count(anchor)==1,anchor
 return s.replace(anchor,anchor+new)
h='ASUSRcsPriSched.hpp'
s=(src/'source'/h).read_text()
fields=['busyEntry','multiAfter','selected','peerScan','peerQueued','peerSkipped','peerVacant']
s=add(s,'noProgress, advancedPastSnapshot;','\n    uint32_t '+', '.join(fields)+';')
s=add(s,'if (*el0Slot != nullptr) {\n\t\tif (singleElBlocks)', '') 
s=s.replace('if (*el0Slot != nullptr) {\n\t\tif (singleElBlocks)','if (*el0Slot != nullptr) {\n        if (samples) ++samples->busyEntry;\n\t\tif (singleElBlocks)')
s=add(s,'if (totalReadyBits > 1u) {','\n                    if (samples) ++samples->multiAfter;')
s=add(s,'const uint64_t peerHidden = ready[p] & ~pick;','\n                if (samples) ++samples->selected;')
s=add(s,'if (peerHidden) {','\n                    if (samples) ++samples->peerScan;')
s=add(s,'const uint8_t *pch = schedChannels[cand];','\n                            if (samples) ++samples->peerSkipped;')
s=add(s,'if (pHead != pTail) {','\n                                if (samples) { ++samples->peerQueued; --samples->peerSkipped; }')
s=add(s,'if (nextCur < 0) nextCur = bit;','\n                        if (samples && nextCur==bit) ++samples->peerVacant;')
(out/'source'/h).write_text(s)
s=(src/'source/kern_gen11.cpp').read_text().replace('"v9bf2-bcs5-ctx2"','"v9bf2-bcs5-ctx2-q1"')
s=add(s,'static ASUSRcsPriSched::QueueSamples gXeQueueTotals{};','\n#include "AsusQ1.hpp"\nstatic AsusQ1::Probe q1Probe[3] = {};')
s=add(s,'if (obs.advancedPastSnapshot) __atomic_fetch_add(&gXeQueueTotals.advancedPastSnapshot,obs.advancedPastSnapshot,__ATOMIC_RELAXED);',''.join(f'\n        if (obs.{k}) __atomic_fetch_add(&gXeQueueTotals.{k},obs.{k},__ATOMIC_RELAXED);' for k in fields))
s=add(s,'if (eng == 2) __atomic_fetch_add(&gXeBcsDeferOnly, 1u, __ATOMIC_RELAXED);','\n                    if (eng<3) q1Probe[eng].sample(true,[]{return mach_absolute_time();});')
s=add(s,'q1Probe[eng].sample(true,[]{return mach_absolute_time();});\n\t\t\t\t\treturn;\n\t\t\t\t}', '\n                if (eng<3) q1Probe[eng].sample(false,[]{return mach_absolute_time();});')
pub=''.join(f'            pub32("xe-q1-{k.lower()}", __atomic_load_n(&gXeQueueTotals.{k},__ATOMIC_RELAXED));\n' for k in fields)
for i,eng in enumerate(['rcs','ccs','bcs']):
 for name,member in zip('le1 le3 le5 le50 over50 lost first lastlong'.split(),[f'bins[{j}]' for j in range(5)]+['lost','first','lastLong']):
  pub+=f'            pub64("xe-q1-{eng}-{name}", __atomic_load_n(&q1Probe[{i}].{member},__ATOMIC_RELAXED));\n'
s=s.replace('\t\t\tif (allPublished) diagPublishedOnce = true;',pub+'\t\t\tif (allPublished) diagPublishedOnce = true;')
assert s.count('"xe-q1-')==31
(out/'source/kern_gen11.cpp').write_text(s)
