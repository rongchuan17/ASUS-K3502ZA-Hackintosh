from pathlib import Path
import difflib
src=next(Path('..').glob('68-*/候选/source/libxedrv_v24.m')).read_text()
s=src.replace('libxedrv v25 (derived from v24)','libxedrv v29 (derived from v25)').replace('v25-mipqueue','v29-bytefill')
s=s.replace('  id<MTLBuffer> patZero;', '  id<MTLBuffer> bytes[16];\n  id<MTLBuffer> patZero;')
i=s.index('static BOOL xe_fill_as_copy(')
s=s[:i]+Path('工具/small.m').read_text()+s[i:]
a='  id<MTLCommandBuffer> cb = (pat4 != 0'
assert s.count(a)==1
s=s.replace(a,'''  if (pat4 && r.length<=XE_BYTE_DATA && pat4==(pat4&255u)*0x01010101u) {
    unsigned v=pat4&255u;
    id<MTLBuffer> page=xe_byte_source(buf.device,v);
    if(page){
      NSUInteger off=(v%XE_BYTE_GROUP)*XE_BYTE_STRIDE+((r.location+4)&63u);
      ((void(*)(id,SEL,id,NSUInteger,id,NSUInteger,NSUInteger))g_b2b)
        (enc,g_sel_copyB2B,page,off,buf,r.location,r.length);
      return YES;
    }
  }
'''+a)
Path('候选/source/libxedrv_v24.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True))))
for name,v in [('base',src),('new',s)]:
 Path('证据/'+name+'.inc').write_text(v[v.index('#define XE_PAT_LEN '):v.index('// Cópia ALINHADA buffer->buffer')])
