from pathlib import Path
root=Path('候选/q8/source')
orig=next(Path('..').glob('160-*/候选/w1/source'))
def edit(name,pairs):
 s=(orig/name).read_text()
 for a,b in pairs:
  assert s.count(a)==1
  s=s.replace(a,b)
 (root/name).write_text(s)
edit('AsusQ3.hpp',[('#pragma once','#pragma once\n#include "AsusQ8.hpp"'),('struct Trace {','struct Trace {\n    AsusQ8::Trace rcs{};'),('        if(age<2000','        if(e==0 && s.complete && s.last && s.last<s.enter)rcs.record(s.enter,age,cb,newer);\n        if(age<2000')])
edit('kern_gen11.cpp',[('q6-q7-w1"','q6-q7-w1-q8"'),('                static uint64_t gtSample','''                static uint64_t q8Data[4099]={};
                q3.rcs.snapshot(q8Data);
                q8Data[4098]=mach_absolute_time();
                svc->setProperty("xe-q8-rcs",q8Data,sizeof(q8Data));
                static uint64_t gtSample''')])
