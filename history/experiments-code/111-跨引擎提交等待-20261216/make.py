from pathlib import Path
import difflib
s=orig=next(Path('..').glob('86-*/order.mm')).read_text()
def change(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
change('auto q=[dev newCommandQueue];','''auto q=[dev newCommandQueue];
  const bool enabled=getenv("PAIR_EVENT")!=nullptr;
  id<MTLEvent> event=enabled?[dev newEvent]:nil;
  if(enabled&&!event)return 21;
  fprintf(stderr,"EVENT %d %d\\n",j,enabled);''')
change('x.a=ticks();[a commit];','x.a=ticks();if(event)[a encodeSignalEvent:event value:idx+1];[a commit];')
change('b=[q commandBuffer];if(k==0)trace[j][9]', 'b=[q commandBuffer];if(event)[b encodeWaitForEvent:event value:idx+1];if(k==0)trace[j][9]')
change('||waits==0','||(!getenv("PAIR_EVENT")&&waits==0)')
Path('order.mm').write_text(s)
Path('changes.diff').write_text(''.join(difflib.unified_diff(orig.splitlines(True),s.splitlines(True))))
