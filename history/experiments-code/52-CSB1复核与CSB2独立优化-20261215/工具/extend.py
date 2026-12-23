from pathlib import Path
p=Path('工具/test.py')
s=p.read_text().replace('import csv','import json,csv')
s=s.replace('with tempfile.TemporaryDirectory()',"""ref=next(w.parent.glob('49-*/候选/kernel-v9bf2-csb1/source'))
def rename(x):return x.replace('ASUSRcsCsbSettle','CSB1Reference')
reftext=rename((ref/'ASUSRcsCsbSettle.hpp').read_text().replace('#pragma once','')+ '\\nnamespace previous {\\n'+extract(ref)+'\\n}')
rows2=json.loads((w/'证据/new.json').read_text())
assert len(rows2)==250
cpp=cpp.replace('REF_MODULE',reftext).replace('NEW_ROWS',','.join('{'+','.join(map(str,r))+'}' for r in rows2))
with tempfile.TemporaryDirectory()""")
s=s.replace("('edges',w/", "('bcs-boundaries',w/'工具/bcs.cpp'),('edges',w/")
p.write_text(s)
p=Path('工具/replay.cpp.in');s=p.read_text().replace('#include "ASUSRcsCsbSettle.hpp"','#include "ASUSRcsCsbSettle.hpp"\n#include "ASUSBcsCsbSettle.hpp"')
s=s.replace('static unsigned forwarded','static unsigned engine,newLo,newHi,targetType;\nstatic unsigned forwarded').replace('if(delays==arrives)*target=replacement;', 'if(delays==arrives){*target=replacement;if(engine)target[-1]=newLo;}')
s=s.replace(' assert(slot[0]', ''' if(engine){
   assert(slot[0]==0x3ff8018 || slot[0]==0x3ff801c);
   out[0]=(slot[0]&4)?0x888:24;out[1]=0x60000000 | ((slot[1]>>15)<<5);
   targetType=out[0];return 17;
 }
 assert(slot[0]''').replace('struct Pair{','REF_MODULE\nstruct Pair{').replace('slot,ctx,detail;','slot,ctx,detail;')
s=s.replace('bool patched,unsigned arrival','int patched,unsigned arrival').replace('uint8_t *context=ctx;', 'desc[0]=engine;uint8_t *context=ctx;').replace('replacement=t.ctx<<15;', 'replacement=engine?newHi:t.ctx<<15;')
s=s.replace('auto detail=patched?', 'auto detail=patched==2?previous::xeCsbDetail:patched?').replace('auto handler=patched?', 'auto handler=patched==2?previous::xeCsbA2I:patched?')
s=s.replace('z[0]==t.c','z[0]==(engine && arrives<=delays?newLo:t.c)').replace('accepted only by CSB1','accepted by CSB2 vs v9bf2')
s=s.rstrip()[:-1]+'''
 struct Row {unsigned eng;Pair pair;unsigned event;};
 Row data[]={NEW_ROWS};
 for(unsigned i=0;i<249;i++){
   auto &t=data[i];engine=t.eng;
   for(int ver=0;ver<3;ver++){
    assert(run(t.pair,ver,99)&&!delays);
    if(engine)assert(targetType==t.event);
   }
 }
 engine=2;auto &z=data[249].pair;assert(z.ctx==12 && z.d==0x30004);
 newLo=0x3ff8018;newHi=0x60000;
 for(unsigned j=1;j<=9;j++){
   for(int ver:{0,2}){assert(!run(z,ver,j)&&!delays);}
   bool accepted=run(z,1,j);
   assert(accepted==(j<=8) && delays==(j<=8?j:8));
   assert(targetType==(accepted?24:0x888));
 }
 newLo=0x3ff801c;newHi=0x60004;
 assert(run(z,1,2)&&targetType==0x888);
 auto &b=ASUSBcsCsbSettle::stats;
 assert(b.attempts==10 && b.matched==9 && b.unchanged==1 && b.decodedComplete==8 && b.decodedWait==1 && b.changedType==8 && b.rejected==1);
 puts("22:36 replay: 151 RCS + 98 BCS ordinary pairs, 3 versions identical without delay. BCS 12/6: v9bf2 and CSB1 skip, CSB2 settles 1..8, rejects 9, preserves real wait. Single decode.");
}
'''
p.write_text('#include <initializer_list>\n'+s)
