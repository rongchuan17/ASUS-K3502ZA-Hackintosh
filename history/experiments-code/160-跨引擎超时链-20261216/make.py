from pathlib import Path
d=Path('候选/w1/source')
base=next(Path('..').glob('152-*/候选/q7/source'))
def change(name,pairs,out=None):
 s=(base/name).read_text()
 for a,b in pairs:
  assert s.count(a)==1,a
  s=s.replace(a,b)
 (d/(out or name)).write_text(s)
change('ASUSCrossWait.hpp',[
 ('namespace ASUSCrossWait','namespace ASUSWaitMap'),('lanes[2]','lanes[36]'),('0x31574358','0x31504d57'),('==176','==2352'),('==2832','==37648'),('cross-wait v1','wait-map v1'),('(ch!=28 && ch!=32)','ch>=36'),('v.count<=32','!v.count || v.count>64'),
 ('for (uint32_t i=0;i<2;i++) {','''// Read each engine mask once. A snapshot spans multiple reads.
    uint64_t wait=0,work=0;
    bool queues=false;
    for (uint32_t i=0;i<36 && i<v.count;i++) {'''),
 ('idx=i?32u:28u,eng=i+1u','idx=i,eng=i<24?0u:i<32?1u:2u'),
 ('desc=0,wait=0,work=0','desc=0'),
 ('if (read(v.scheduler','if (i==0 || i==24 || i==32) queues=read(v.scheduler'),
 ('read(streamer,0x240,work)) {','read(streamer,0x240,work);\n        if (queues) {'),
 ('if (!hws ||','if (!queues || !l.waitMember || !hws ||'),
 ('if (!needed ||','if (!needed ||')
 ],'ASUSWaitMap.hpp')
change('kern_gen11.cpp',[('#include "ASUSCrossWait.hpp"','#include "ASUSCrossWait.hpp"\n#include "ASUSWaitMap.hpp"'),('gt1-q6-q7"','gt1-q6-q7-w1"')])
change('ASUSUiTimeoutInstall.hpp',[('    if (auto *sdata=', '''    if (auto *map=OSData::withBytesNoCopy(&ASUSWaitMap::buffer,sizeof(ASUSWaitMap::buffer))) {
        ASUSWaitMap::enabled=root->setProperty("asus-wait-map-v1",map);
        map->release();
    }
    if (auto *sdata=''')])
change('ASUSUiTimeoutDiag.hpp',[('    scope=rec;', '''    auto *map=ASUSWaitMap::begin(rec->index,entrySnap.entryEpoch,entrySnap.seq);
    if (map) ASUSWaitMap::observe(map->before,rec->before,schedulerVtable,reader);
    scope=rec;'''),('    ASUSCcsTimeoutObservation::observe','''    if (map) {
        ASUSWaitMap::observe(map->after,rec->after,schedulerVtable,reader);
        ASUSWaitMap::finish(*map,ASUSWakeEpochTrace::currentEpochValue(),result!=nullptr);
    }
    ASUSCcsTimeoutObservation::observe''')])
p=d/'ASUSWaitMap.hpp'
s=p.read_text().replace('TargetOK=8','TargetOK=8, NativeWaitOK=16').replace('uint64_t wait=0,work=0;', 'uint64_t wait=0,work=0,streamer=0;').replace('own=0,streamer=0,desc=0','own=0,desc=0')
s=s.replace('        if (ok) { l.targetDone=done; l.valid|=TargetOK; }','''        if (ok) { l.targetDone=done; l.valid|=TargetOK; }
        // Require the native waiter entry as well as the status-page descriptor.
        const uint64_t slot=0x1408u+32u*idx;
        uint64_t item=0,item2=0,mask=0;
        if (ok && read(streamer,slot,item) && (item&0x10000u) &&
            (item&0xffffu)==target && uint32_t(item>>32)==needed &&
            read(streamer,0x3c0,mask) && ((mask>>idx)&1u) &&
            read(streamer,slot,item2) && item==item2) l.valid|=NativeWaitOK;''')
p.write_text(s)
