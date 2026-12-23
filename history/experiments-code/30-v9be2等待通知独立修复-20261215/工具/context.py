"""Use this boot only. Reuse read-only test binaries and the original comparator settings."""
from live import *
out=evidence
initial=load(out/'initial.json')
boot=initial['session']
daily.e=out
candidate=root/'候选/metal-v422/libv9mtlinitfix.dylib'
digest='d44090133e7964d0bc971ab3ecc8bd0a2024a74e74360681f86aa0be0a404c67'
def state():
 x=post.state()
 check(x['runtime_details']['boot_session']==boot and x['install_details']==initial['state']['install_details'],'boot/installation')
 check(x['runtime_details']['loaded_uuid'].upper()==post.uid and x['runtime_details']['build_tag']==post.tag,'driver')
 check(not any(x['runtime_details']['zero_counters'].values()) and not x['runtime_details']['reports']['current_boot'],'health')
 return x
def verify(credits):
 check(credits==16 and sha(candidate)==digest,'parameters')
 a=daily.checked()
 check(a['boot']==boot and a['mode']==standard==initial['mode'],'setting changes')
 return a
