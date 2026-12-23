from pathlib import Path
src=next(Path('..').glob('181-*/候选/q8/source'))
def edit(name,*pairs):
 s=(src/name).read_text()
 for a,b in pairs:
  assert s.count(a)==1
  s=s.replace(a,b)
 (Path('候选/w2/source')/name).write_text(s)
edit('kern_gen11.cpp',('#include "ASUSWaitMap.hpp"','#include "ASUSWaitMap.hpp"\n#include "AsusW2.hpp"'),('q6-q7-w1-q8"','q6-q7-w1-q8-w2"'))
edit('ASUSUiTimeoutInstall.hpp',('    if (auto *map=OSData::','''    if (auto *ccs=OSData::withBytesNoCopy(&AsusW2::buffer,sizeof(AsusW2::buffer))) {
        AsusW2::enabled=root->setProperty("asus-ccs-timeout-v2",ccs);
        ccs->release();
    }
    if (auto *map=OSData::'''))
edit('ASUSUiTimeoutDiag.hpp',('    if (map) ASUSWaitMap::observe(map->before','''    auto *ccs=AsusW2::begin(rec->index,entrySnap.entryEpoch,entrySnap.seq);
    if(ccs)AsusW2::observe(ccs->before,rec->before,schedulerVtable,reader);
    if (map) ASUSWaitMap::observe(map->before'''),('        ASUSWaitMap::finish(*map,ASUSWakeEpochTrace::currentEpochValue(),result!=nullptr);\n    }','''        ASUSWaitMap::finish(*map,ASUSWakeEpochTrace::currentEpochValue(),result!=nullptr);
    }
    if(ccs){
        AsusW2::observe(ccs->after,rec->after,schedulerVtable,reader);
        AsusW2::finish(*ccs,ASUSWakeEpochTrace::currentEpochValue());
    }'''))
