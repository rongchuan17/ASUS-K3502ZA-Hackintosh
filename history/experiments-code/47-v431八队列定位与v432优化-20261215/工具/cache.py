from pathlib import Path
p=Path('候选/source/v9depthfix.m')
s=(next(Path('..').glob('46-*'))/'候选/metal-v431/source/v9depthfix.m').read_text()
s=s.replace('static id v9_color_target',Path('工具/cache.m').read_text()+'static id v9_color_target')
s=s.replace('    if(!sa.size || !sa.align) return nil;','''    if(!sa.size || !sa.align) return nil;
    bool cacheable=sa.size<=512*1024;
    if(cacheable){
        id reused=v9_try_reuse(dev,td,sa);
        if(reused)return reused;
    }''').replace('        return [heap newTextureWithDescriptor:td];\n    } @finally {','''        id texture=[heap newTextureWithDescriptor:td];
        if(texture && cacheable)v9_remember(heap,dev,sa);
        return texture;
    } @finally {''')
p.write_text(s)
