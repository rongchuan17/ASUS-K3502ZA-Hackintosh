from pathlib import Path
p=Path('工具')
s=(p/'memory.m').read_text()
s=s.replace('static __weak id watched[K],stores[K];','static __weak id watched[K],stores[K],shared,source;')
s=s.replace('textures=%d heaps=%d','textures=%d heaps=%d shared=%d source=%d').replace('stats.blocks_in_use,tex,heaps);','stats.blocks_in_use,tex,heaps,shared!=nil,source!=nil);')
s=s.replace('id<MTLDevice>d,id<MTLCommandQueue>q,int seq','id<MTLDevice>d,int seq')
s=s.replace('    MTLTextureDescriptor*td=', '''    if(getenv("BUFFER_CONTROL")){
        if(seq<48){
            id<MTLBuffer> buf=[d newBufferWithLength:sz*N options:MTLResourceStorageModeShared];
            assert(buf);shared=buf;
            memset(buf.contents,seq,sz*N);
            snap(d,seq,"live");
            printf("BUFFER seq=%d bytes=%d\\n",seq,sz*N);
        }
        return;
    }
    MTLTextureDescriptor*td=''')
a=s.index('    id<MTLBuffer>buf=')
b=s.index('int main(){')
s=s[:a]+'''    assert(multi);source=multi;
    snap(d,seq,"live");
    printf("BATCH seq=%d w=%d h=%d bgra=%d new=288\\n",seq,w,h,b);
}
'''+s[b:]
s=s.replace('    id<MTLCommandQueue>q=[d newCommandQueue];assert(q&&[d supportsTextureSampleCount:4]);','    assert(d&&[d supportsTextureSampleCount:4]);').replace('run(d,q,seq)','run(d,seq)')
assert not any(x in s for x in ['newCommandQueue','commandBuffer','commit]','CommandEncoder'])
(p/'alloc_only.m').write_text(s)
s='#include <dlfcn.h>\n'+s
s=s.replace('    assert(d&&[d supportsTextureSampleCount:4]);','''    assert(d&&[d supportsTextureSampleCount:4]);
    void *handle=dlopen(getenv("DYLD_INSERT_LIBRARIES"),RTLD_NOLOAD|RTLD_LAZY);
    assert(handle);
    void (*queue)(void)=dlsym(handle,"v9mtlinitfix_ensure_installed");
    void (*depth)(void)=dlsym(handle,"v9depthfix_ensure_installed");
    void (*stats)(uint64_t*,uint64_t*,int*,int*)=dlsym(handle,"v9depthfix_get_stats");
    assert(queue&&depth&&stats);
    queue();depth();
    int installed=0,failed=0;stats(NULL,NULL,&installed,&failed);
    assert(installed&&!failed);''')
(p/'alloc_only.m').write_text(s)
