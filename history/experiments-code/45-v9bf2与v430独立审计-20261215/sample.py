import datetime,json,re,subprocess,time,sys
def read():
    data=subprocess.check_output(['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-w','0'],text=True)
    row={'time':datetime.datetime.now().astimezone().isoformat()}
    for name,value in re.findall(r'"(xe-[^"]+)" = (\d+)',data):
        if re.match(r'xe-(perf-.*submits|stranded-|rcs-q-|gt-|rec-(resets|on|pend-|unknown-skips|sigmask)|wake-.*timeout-count|.*-wait-timeouts|fwack-.*timeouts|csb-sem-fix-|fw-active-submitters)',name):row[name]=int(value)
    assert all(k in row for k in ['xe-rec-resets','xe-stranded-null-timeouts','xe-wake-timeout-count'])
    return row
for i in range(int(sys.argv[1])):
    if i:time.sleep(2)
    print(json.dumps(read()),flush=True)
