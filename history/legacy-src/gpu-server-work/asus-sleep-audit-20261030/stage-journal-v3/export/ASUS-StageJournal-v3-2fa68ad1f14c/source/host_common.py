from pathlib import Path
import hashlib
import re
import subprocess

def command(args):return subprocess.run(args,capture_output=True,text=True,check=True).stdout
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def files(path):return {str(p.relative_to(path)):digest(p) for p in sorted(path.rglob('*')) if p.is_file()}

def verify_volume(expected):
    mount=re.search(r'^/dev/(\S+) on /Volumes/OC \(',command(['/sbin/mount']),re.M)
    if not mount:raise ValueError('expected volume absent')
    blocks=[b for b in command(['/usr/sbin/ioreg','-r','-c','IOMedia','-l','-w0']).split('+-o ') if f'"BSD Name" = "{mount[1]}"' in b]
    if len(blocks)!=1 or f'"UUID" = "{expected}"' not in blocks[0]:raise ValueError('partition UUID mismatch')
    entry=re.search(r'id (0x[0-9a-f]+),',blocks[0])[1];stack=[];chain=[]
    for line in command(['/usr/sbin/ioreg','-p','IOService','-w0']).splitlines():
        if '+-o ' not in line:continue
        depth=line.index('+-o ')
        while stack and stack[-1][0]>=depth:stack.pop()
        stack.append((depth,line[depth+4:]))
        if f'id {entry},' in line:chain=[value for _,value in stack];break
    if not any('UMaster' in value and 'IOUSBHostDevice' in value for value in chain):raise ValueError('USB ancestry mismatch')
    return mount[1]

