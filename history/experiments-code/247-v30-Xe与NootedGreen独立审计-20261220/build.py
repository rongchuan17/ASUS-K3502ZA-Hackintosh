from pathlib import Path as P
import os,subprocess
D=P(__file__).resolve().parent
os.chdir(D.parent)
def build(src,name,frameworks):
    cc=['clang++','-std=c++17'] if src.suffix=='.mm' else ['clang']
    cmd=cc+['-Wno-deprecated-declarations','-O2','-fobjc-arc']
    for fw in ('Foundation Metal CoreFoundation '+frameworks).split():cmd+=['-framework',fw]
    subprocess.run(cmd+[src,'-o',D/name],check=True)
for n in ['video-first','video']:
    build(D/(n+'.m'),n+'-frames','AVFoundation CoreVideo CoreMedia VideoToolbox')
build(next(P().glob('07-*/20261210-143225*/isolated-fixes/verify_strict_hardware_video.mm')),'strict','AVFoundation CoreVideo CoreMedia VideoToolbox')
src=next(P().glob('246-*/userland/tests/test_xproc_renderbox_live.mm')).read_text()
a=src.index('            IOSurfaceLock(')
b=src.index('            CFRelease(surf);',a)
src=src[:a]+r'''            if (IOSurfaceLock(surf,kIOSurfaceLockReadOnly,NULL)) return 6;
            const uint8_t *base=(const uint8_t*)IOSurfaceGetBaseAddress(surf);
            size_t bpr=IOSurfaceGetBytesPerRow(surf);
            if(!base || bpr<4096 || IOSurfaceGetHeight(surf)<1024) return 7;
            bool wrong=false,black=true;
            int expected=(msg.frame&1)?921:614;
            for(int y=0;y<9;y++)for(int x=0;x<9;x++){
                uint32_t px=*(const uint32_t*)(base+(32+120*y)*bpr+(32+120*x)*4);
                for(int shift=0;shift<=20;shift+=10){
                    int chan=(px>>shift)&1023;
                    if(chan)black=false;
                    if(abs(chan-expected)>40)wrong=true;
                }
                if((px>>30)!=3)wrong=true;
            }
            if(IOSurfaceUnlock(surf,kIOSurfaceLockReadOnly,NULL))return 8;
            bad+=wrong;full_black+=black;
'''+src[b:]
src=src.replace('if (pid == 0)', 'if (pid < 0) return 9; if (pid == 0)').replace('qRB.label = @"RenderBox";','qRB.label = argc>2 ? @"com.apple.RenderBox.audit" : @"RenderBox";').replace('[cb commit];','if(!tex || !enc || !cb)return 5; [cb commit];').replace('(void)read(sv[0], &ack, 4);','if(read(sv[0], &ack, 4)!=4)return 6;')
src=src.replace('if (fv410) fv410', '''if (!fv410) {
            void *h=dlopen("/Library/GPUBundles/V9AV1/libv9hdr10sync.dylib",RTLD_NOLOAD|RTLD_NOW);
            if(h)fv410=(get_v410_fn)dlsym(h,"v9hdr10sync_get_v410_stats");
        }
        if (fv410) fv410''')
(D/'grid.mm').write_text(src)
build(D/'grid.mm','grid','IOSurface')
