from pathlib import Path
p=Path(__file__).parent
s=(p/'heap.m').read_text().replace('hd.size=(sa.size+0xffff)&~(NSUInteger)0xffff;', 'hd.size=heap==1?sa.size:((sa.size+0xffff)&~(NSUInteger)0xffff);').replace('int sizes[]={16,32,48,64,96,128,256};','int sizes[]={13,32,48,64,128,256,512};\n    for(int bgra=0;bgra<=1;bgra++)').replace('mode<=3','mode<=2').replace('WithPixelFormat:MTLPixelFormatRGBA8Unorm','WithPixelFormat:bgra?MTLPixelFormatBGRA8Unorm:MTLPixelFormatRGBA8Unorm').replace('one=tex(d,td,mode&1)','one=tex(d,td,mode)').replace('multi=tex(d,td,mode&2)','multi=tex(d,td,0)').replace('p[0]==','p[bgra?2:0]==').replace('!p[2]', '!p[bgra?0:2]').replace('printf("width=%d mode=%d wrong=%d\\n",w,mode,total);', 'printf("bgra=%d width=%d mode=%d wrong=%d allocated=%lu heap=%lu\\n",bgra,w,mode,total,one.allocatedSize,one.heap.size);')
(p/'format.m').write_text(s)
(p/'format.py').write_text((p/'modes.py').read_text().replace("'modes'","'format'"))
