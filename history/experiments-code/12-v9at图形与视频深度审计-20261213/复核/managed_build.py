from pathlib import Path
f=Path(__file__).resolve().parent
s=(f/'mipcheck.m').read_text().replace('MTLStorageModePrivate','MTLStorageModeManaged')
s=s.replace('id<MTLCommandBuffer>c=[q commandBuffer];id<MTLBlitCommandEncoder>b=[c blitCommandEncoder];','id<MTLCommandBuffer>c;id<MTLBlitCommandEncoder>b;')
i=s.index('  [b copyFromBuffer:');j=s.index(' if(generate)',i)
s=s[:i]+'''  [t replaceRegion:MTLRegionMake2D(0,0,MAX(1,w>>lv),MAX(1,h>>lv)) mipmapLevel:lv withBytes:(uint8_t*)src.contents+256*h*lv bytesPerRow:256];
 }
'''+s[j:]
s=s.replace('int dims[]={1,2,3,4,5,6,7,8,9,16,32};','int dims[]={1,2,3,4,5,6,7,8,9,16,32}, heights[]={1,2,3,4,5,6,7,8,9,16,32,128,512};').replace('j<11;j++','j<13;j++').replace('dims[i],dims[j]','dims[i],heights[j]')
(f/'managed.m').write_text(s)
