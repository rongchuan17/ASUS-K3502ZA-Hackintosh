from pathlib import Path
p=Path('候选/source/queue-candidate.m')
s=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
for name in ('renderEncDesc','compEnc','compEncType','compEncDesc'):
 i=s.index('static id hook_'+name+'(')
 j=s.index('\n}',i)
 a=s[i:j]
 assert 'return enc;' in a
 a=a.replace('{','{\n    uint64_t h0=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);',1).replace('    id enc = g_orig_', '    uint64_t h1=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);\n    id enc = g_orig_').replace('    if (__builtin_expect(enc != nil','    uint64_t h2=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);\n    if (__builtin_expect(enc != nil').replace('    return enc;', '''    uint64_t h3=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    if(h3-h0>=1000000) fprintf(stderr,"HOOK %s %llu %llu %llu %llu\\n",__func__,h0,h1,h2,h3);
    return enc;''')
 s=s[:i]+a+s[j:]
p.write_text(s)
