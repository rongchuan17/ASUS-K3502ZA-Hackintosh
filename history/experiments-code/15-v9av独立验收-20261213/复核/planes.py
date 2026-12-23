from pathlib import Path
import sys,subprocess as sp
f=Path(__file__).resolve().parent
z=Path(sys.argv[1]);e=f.parent/'证据'
if sys.argv[2]=='build':
 s=(f.parents[1]/'11-v9at补充专项审计-20261213/复核/video.m').read_text()
 s=s[:s.index('static BOOL hashFrame')]+(f/'planes.inc').read_text()+s[s.index('int main('):]
 i=s.index('        id<MTLDevice> dev');j=s.index('        setvbuf',i)
 s=s[:i]+'''        device=MTLCreateSystemDefaultDevice();queue=[device newCommandQueue];
        if(!queue||CVMetalTextureCacheCreate(NULL,NULL,device,NULL,&cache))return 4;
'''+s[j:]
 s=s.replace('if (hashFrames && !hashFrame(image, pts)) hashErrors++;','planes(image);').replace('BOOL hashFrames = getenv("K3502ZA_VT_FRAME_SHA256") != NULL;','')
 s=s.replace('        return frames &&', '''        printf("mapped=%d,%d bad=%d,%d failed=%d,%d\\n",mapped[0],mapped[1],bad[0],bad[1],failed[0],failed[1]);CFRelease(cache);
        return mapped[0]==frames&&mapped[1]==frames&&!bad[0]&&!bad[1]&&frames &&''')
 s=s.replace('NULL, NULL, &session);','(__bridge CFDictionaryRef)@{(__bridge NSString*)kCVPixelBufferMetalCompatibilityKey:@YES,(__bridge NSString*)kCVPixelBufferIOSurfacePropertiesKey:@{}}, NULL, &session);')
 (f/'planes.m').write_text(s)
 sp.run(['clang','-fobjc-arc','-O2','-Wno-deprecated-declarations',f/'planes.m','-o',z/'planes']+sum([['-framework',v] for v in 'Foundation AVFoundation Metal VideoToolbox CoreVideo CoreMedia'.split()],[]),check=True)
else:
 samples,=(f.parents[1]/'07-增量诊断/20261201-AV1硬解适配').glob('05-*/samples')
 for n in ('h264-1080p-8bit','vp9-1080p-8bit','av1-1080p-8bit','av1-1080p-10bit','av1-4k-8bit','av1-4k-10bit'):
  p=sp.run([z/'planes',samples/(n+'.mp4'),'hardware'],capture_output=True,text=True,timeout=50)
  print(n,'rc',p.returncode,p.stdout,p.stderr,flush=True)
  if p.returncode not in (0,1):break
