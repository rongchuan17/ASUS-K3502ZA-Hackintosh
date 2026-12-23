from pathlib import Path
s=Path('present.mm').read_text()
def edit(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
edit('int main(int argc','#include "ui.inc"\nint main(int argc')
edit('NSMaxX(f)-352,NSMinY(f)+16,336,192','NSMaxX(f)-760,NSMinY(f)+16,744,192')
edit('w.contentView.wantsLayer=YES;w.contentView.layer=panel;panel.frame=w.contentView.bounds;panel.drawableSize=[w convertRectToBacking:w.contentView.bounds].size;', '''NSView *probe=[[NSView alloc]initWithFrame:NSMakeRect(0,0,336,192)];
 w.contentView.wantsLayer=YES;[w.contentView addSubview:probe];
 probe.wantsLayer=YES;probe.layer=panel;panel.frame=probe.bounds;panel.drawableSize=[w convertRectToBacking:probe.bounds].size;
 buildColumns(w.contentView);''')
edit('active=true;double until','startColumns();active=true;double until')
edit('active=false;CVDisplayLinkStop(link);','active=false;[timer invalidate];fprintf(stderr,"updates %u\\n",updates);CVDisplayLinkStop(link);')
Path('ui.mm').write_text(s)
