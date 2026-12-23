from pathlib import Path as P
import subprocess,os
D=P(__file__).resolve().parent
os.chdir(D.parent)
p=next(P().glob('239-*/tests/test_xe_opencl_live.c'))
src=p.read_text()
i=src.index('static int test_compute_stress')
a=src.index('    err |= clEnqueueReadBuffer',i)
b=src.index('    clReleaseKernel',a)
src=src[:i]+src[i:a].replace('h[i] = 1.0f;', 'h[i] = (float)(i % 256) / 512.0f;')+r'''    err |= clEnqueueReadBuffer(q, b, CL_TRUE, 0, N*16, h, 0, NULL, NULL);
    int bad=(err!=CL_SUCCESS);
    float ref[256];
    for(int j=0;j<256;j++){
        float x=(float)j/512.0f;
        for(int it=0;it<iters*16;it++)x=fmaf(x,0.9999f,alpha);
        ref[j]=x;
    }
    for(size_t c=0;c<N*4;c++)if(!isfinite(h[c])||fabsf(h[c]-ref[c%256])>1e-5f)bad++;
    float first=h[0];
    printf("audit elements=%zu expected[0]=%.8f tol=1e-5\n",N*4,ref[0]);
'''+src[b:].replace('dt, h[0], err, bad','dt, first, err, bad')
(D/'ocl.c').write_text(src)
def run(*args):subprocess.run(args,check=True)
run('clang','-O2',D/'ocl.c','-framework','OpenCL','-o',D/'ocl')
run('clang','-O2','-fno-objc-arc',next(P().glob('244-*/tests/test_v444_live_gpu.m')),'-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation','-o',D/'mtl')
s=(D/'video.m').read_text().split('    int x=test(')[0]
s+='    int rc=0;\n'
for name in ['av1-1080p-8bit','av1-1080p-10bit','vp9-1080p-8bit']:
    path=next(P().glob('07-*/20261201-AV1*/05-*/samples/'+name+'.mp4')).resolve()
    s+=f'    rc+=test(@"{path}");\n'
(D/'media.m').write_text(s+'    return rc;}}\n')
run('clang','-O2','-Wno-deprecated-declarations','-fobjc-arc',D/'media.m','-framework','Foundation','-framework','Metal','-framework','AVFoundation','-framework','VideoToolbox','-framework','CoreVideo','-framework','CoreMedia','-framework','CoreFoundation','-o',D/'media')
