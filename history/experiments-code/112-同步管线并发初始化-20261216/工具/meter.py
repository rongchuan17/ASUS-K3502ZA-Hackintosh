from pathlib import Path
import subprocess as sp
for name,src in [('A',next(Path('..').glob('67-*/候选/source'))),('B',Path('候选/source'))]:
 s=(src/'queue-candidate.m').read_text()
 line='id<MTLLibrary> lib = [(id<MTLDevice>)dev newLibraryWithSource:src options:nil error:&err];'
 assert s.count(line)==1
 s=s.replace(line,'uint64_t startC=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);\n        '+line+'\n        uint64_t endC=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);')
 a=s.index('            [lib release];',s.index(line))
 b=s.index('\n    }',a)
 s=s[:b]+'''
        uint64_t endP=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        fprintf(stderr,"BUILD %llu %llu %llu %d\\n",startC,endC,endP,newPipe!=nil);'''+s[b:]
 p=Path('证据')/(name+'.m');p.write_text(s)
 lib=str(p.with_suffix('.dylib'))
 sp.run(['clang','-O2','-Werror','-dynamiclib','-fblocks','-fno-objc-arc','-fobjc-weak','-I'+str(src),'-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib',str(p),'-o',lib],check=True)
 sp.run(['codesign','-f','-s','-',lib],check=True)
 sp.run(['codesign','--verify','--strict',lib],check=True)
