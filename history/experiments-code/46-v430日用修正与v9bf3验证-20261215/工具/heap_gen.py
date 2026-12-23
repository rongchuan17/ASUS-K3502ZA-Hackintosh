from pathlib import Path
p=Path(__file__).parent
s=(p/'resolve.m').read_text().replace('int main(void)', '''static id<MTLTexture> tex(id<MTLDevice>d, MTLTextureDescriptor *td, int heap) {
    if(!heap)return [d newTextureWithDescriptor:td];
    MTLSizeAndAlign sa=[d heapTextureSizeAndAlignWithDescriptor:td];
    MTLHeapDescriptor *hd=[MTLHeapDescriptor new];
    hd.storageMode=td.storageMode;hd.hazardTrackingMode=MTLHazardTrackingModeTracked;
    hd.size=(sa.size+0xffff)&~(NSUInteger)0xffff;
    id<MTLHeap> h=[d newHeapWithDescriptor:hd];
    return [h newTextureWithDescriptor:td];
}
int main(void)''').replace('    MTLTextureDescriptor *td=', '''
    int sizes[]={16,32,48,64,96,128,256};
    for(int n=0;n<7;n++)for(int mode=0;mode<=3;mode++)@autoreleasepool{
    int w=sizes[n],pitch=(w*4+255)&~255,sz=pitch*w;
    MTLTextureDescriptor *td=''').replace('width:32 height:32','width:w height:w').replace('one=[d newTextureWithDescriptor:td]','one=tex(d,td,mode&1)').replace('multi=[d newTextureWithDescriptor:td]','multi=tex(d,td,mode&2)').replace('32,32,1','w,w,1').replace('8192','sz').replace('Row:256','Row:pitch').replace('<32','<w').replace('y*256','y*pitch').replace('i<12','i<6').split('    if(total)')[0]+'''    printf("width=%d mode=%d wrong=%d\\n",w,mode,total);
    }
    return 0;
}}
'''
(p/'heap.m').write_text(s)
(p/'heap.py').write_text((p/'modes.py').read_text().replace("'modes'","'heap'"))
