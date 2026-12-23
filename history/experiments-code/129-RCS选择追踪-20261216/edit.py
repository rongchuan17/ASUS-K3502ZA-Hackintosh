from pathlib import Path
import difflib
root=Path('候选/q5/source')
base=next(Path('..').glob('123-*/候选/q4/source'))
def one(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
def save():
 (root/name).write_text(s)
 Path(name+'.diff').write_text(''.join(difflib.unified_diff((base/name).read_text().splitlines(True),s.splitlines(True))))
name='ASUSRcsPriSched.hpp'
s=(base/name).read_text()
one('#pragma once','#pragma once\n#include "AsusQ5.hpp"')
one('tierBindCounts[kPriTiers] = nullptr)', 'tierBindCounts[kPriTiers] = nullptr, AsusQ5::Choice *choice = nullptr)')
one('if (armedBit4) {','bool remains = false;\n            if (armedBit4) {')
one('if (samples && !used)','remains = used && advanced < ((tail - origHead) & kChanRingMask);\n                if (samples && !used)')
one('if (samples) ++samples->selected;', '''if (samples) ++samples->selected;
                if (choice) choice->record(unsigned(bit),unsigned(p),(tail-firstIdx)&kChanRingMask,remains,start==unsigned(bit));''')
one('if (nextCur < 0) nextCur = bit;', 'if (choice) choice->peer(nextCur,unsigned(bit));\n                        if (nextCur < 0) nextCur = bit;')
save()
name='kern_gen11.cpp'
s=(base/name).read_text()
one('q4-slot3','q5-slot3')
one('static AsusQ4::Trace q4{};','static AsusQ4::Trace q4{};\nstatic AsusQ5::Trace q5{};')
one('ASUSRcsPriSched::QueueSamples obs{};', 'ASUSRcsPriSched::QueueSamples obs{};\n        AsusQ5::Choice choice{};')
one('cs + 0x3c0), tierBindCounts);','cs + 0x3c0), tierBindCounts, &choice);\n        if (obs.selected) q5.append(choice,mach_absolute_time());')
a='svc->setProperty("xe-q4-trace",rare,sizeof(rare));'
one(a,a+'''
                static uint64_t choices[2051]={};
                q5.snapshot(choices);
                choices[2050]=mach_absolute_time();
                svc->setProperty("xe-q5-trace",choices,sizeof(choices));''')
save()
