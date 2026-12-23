import subprocess,datetime,time,re
print('time,recovery,rec801,orphanBytes,objects,inUse,gart,gart-inUse-orphan')
for i in range(31):
    s=subprocess.check_output(['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-l','-w0'],text=True)
    stats=next(l for l in s.splitlines() if '"PerformanceStatistics" =' in l)
    def get(k,line=stats):return int(re.search('"'+k+r'"\s*=\s*(\d+)',line)[1])
    o=get('orphanedReusableSysMemoryBytes')
    g=get('gartUsedBytes')
    u=get('inUseSysMemoryBytes')
    print(datetime.datetime.now().isoformat(timespec='seconds'),get('recoveryCount'),get('xe-rec-801-seen',s),o,get('orphanedReusableSysMemoryCount'),u,g,g-u-o,sep=',',flush=True)
    if i<30:time.sleep(5)
