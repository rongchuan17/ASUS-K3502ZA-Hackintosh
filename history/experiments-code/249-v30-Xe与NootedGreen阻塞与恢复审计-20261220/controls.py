from pathlib import Path
import subprocess,tempfile
d=Path(__file__).resolve().parent
s=(d/'callback.m').read_text().replace('int main(void)','int main(int argc,char **argv)')
s=s.replace('    IOSurfaceRef surf=', '''    int kind=argc>1?atoi(argv[1]):0;
    id<MTLSharedEvent> ready=nil;
    if(kind==2){ready=[d newSharedEvent]; if(!ready)return 10; ready.signaledValue=1;}
    printf("variant=%d\\n",kind);
    IOSurfaceRef surf=''')
s=s.replace('tex=[d newTextureWithDescriptor:td iosurface:surf plane:0]', 'tex=kind==1?[d newTextureWithDescriptor:td]:[d newTextureWithDescriptor:td iosurface:surf plane:0]')
s=s.replace('            MTLRenderPassDescriptor *rp=', '''            if(kind==2)[cb encodeWaitForEvent:ready value:1];
            MTLRenderPassDescriptor *rp=''')
s=s.replace('            uint64_t t0=now();','            if(kind==3)dispatch_semaphore_signal(client);\n            uint64_t t0=now();')
s=s.replace('            dispatch_semaphore_signal(client);','            if(kind!=3) dispatch_semaphore_signal(client);')
s=s.replace('            [cb waitUntilCompleted];','            [cb waitUntilCompleted];')
(d/'controls.m').write_text(s)
subprocess.run(['clang','-fobjc-arc','-fblocks','-O2','-framework','Foundation','-framework','IOSurface','-framework','Metal',d/'controls.m','-o',d/'controls'],check=True)
