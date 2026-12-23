from pathlib import Path
import shutil
base=next(Path('..').glob('65-*/候选/bcs'))
rcs=next(Path('..').glob('64-*/候选/rcs3/source/ASUSRcsPriSched.hpp'))
h=rcs.read_text().replace('struct QueueSamples {','''struct QueueSamples {
    uint32_t placement[4], emptyPreferred, failedPreferred;''')
h=h.replace('if(service){\n                    const uint32_t seq=', '''if(samples) ++samples->placement[p];
                if(service){
                    const uint32_t seq=''')
h=h.replace('if(tryTier(preferred,ret))return ret;', '''if(tryTier(preferred,ret))return ret;
        // The preferred scan is the first scan, and kernel samples are local to this call.
        if(samples){
            if(samples->nonemptyCalls) ++samples->failedPreferred;
            else if(samples->emptyProbes) ++samples->emptyPreferred;
        }''')
# Preserve layout of the original five members and zero initializers in old tests.
h=h.replace('    uint32_t placement[4], emptyPreferred, failedPreferred;\n','').replace('noProgress, advancedPastSnapshot;', 'noProgress, advancedPastSnapshot;\n    uint32_t placement[4], emptyPreferred, failedPreferred;')
assert h.count('++samples->placement')==1
fields={f'placement[{i}]':f'placed-{i}' for i in range(4)}
fields.update(emptyPreferred='preferred-empty',failedPreferred='preferred-failed')
for v in ['Control','Rotate']:
 dst=Path('候选')/v
 shutil.copytree(base/'source',dst/'source')
 (dst/'build.py').write_text((base/'build.py').read_text().replace('Bcs5','Bcs5'+v))
 (dst/'source'/rcs.name).write_text(h)
 p=dst/'source/kern_gen11.cpp'
 s=p.read_text().replace('v9bf2-bcs5','v9bf2-bcs5-'+v.lower())
 key='static ASUSRcsPriSched::QueueSamples gXeQueueTotals{};'
 s=s.replace(key,key+'\nstatic ASUSRcsPriSched::Service gBgService{};\nstatic constexpr bool kAsusRotate = '+('true' if v=='Rotate' else 'false')+';')
 key='reinterpret_cast<const uint64_t *>(cs + 0x3c0), tierBindCounts);'
 assert s.count(key)==1
 s=s.replace(key,key[:-2]+', kAsusRotate ? &gBgService : nullptr);')
 a=s.index('        if (obs.emptyProbes)')
 s=s[:a]+''.join(f'        if (obs.{x}) __atomic_fetch_add(&gXeQueueTotals.{x},obs.{x},__ATOMIC_RELAXED);\n' for x in fields)+s[a:]
 a=s.index('            pub32("xe-rcs-q-empty-probes"')
 pub=''.join(f'            pub32("xe-rcs-{y}",__atomic_load_n(&gXeQueueTotals.{x},__ATOMIC_RELAXED));\n' for x,y in fields.items())
 pub+=''.join(f'            pub32("xe-bg-service-{x}",__atomic_load_n(&gBgService.{x},__ATOMIC_RELAXED));\n' for x in ['placed','attempts','grants'])
 s=s[:a]+pub+s[a:]
 p.write_text(s)
