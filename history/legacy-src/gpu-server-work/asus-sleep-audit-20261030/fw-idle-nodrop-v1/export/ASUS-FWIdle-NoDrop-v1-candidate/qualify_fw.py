"""Pure offline checks of actual read-only driver state, never boot args alone."""
import re

def qualify(text,accelerators):
    values={}
    for line in text.splitlines():
        match=re.fullmatch(r'debug\.(ngreen_asus_fw_(?:drop|route)):\s*([01])\s*',line)
        if not match or match[1] in values:
            return {'qualified':False,'error':'unexpected, duplicate or malformed sysctl state'}
        values[match[1]]=int(match[2])
    found=[]
    def walk(x):
        if isinstance(x,list):
            for v in x:walk(v)
        elif isinstance(x,dict):
            if 'xe-fw-leakdrops' in x:found.append(x)
            walk(x.get('IORegistryEntryChildren',[]))
    walk(accelerators)
    if len(found)!=1:return {'qualified':False,'error':'need exactly one accelerator with FW telemetry','actual':values}
    count=found[0]['xe-fw-leakdrops']
    good=(values=={'ngreen_asus_fw_drop':0,'ngreen_asus_fw_route':1} and type(count) is int and count==0)
    return {'qualified':good,'actual':values,'leak_drop_count':count,
            'scope':'Actual globals: idle-drop disabled, existing SafeForceWake route retained. Does not prove sleep success or disable the GGTT worker.'}
