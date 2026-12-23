import subprocess,sys,pathlib,hashlib,re
for item in sys.argv[1:]:
 p=pathlib.Path(item)
 h=subprocess.check_output(['otool','-l',item],text=True)
 size,offset=re.search(r'sectname __text\s+segname __TEXT\s+addr \S+\s+size (\S+)\s+offset (\d+)',h).groups()
 data=p.read_bytes()[int(offset):int(offset)+int(size,0)]
 print(subprocess.check_output(['dwarfdump','--uuid',item],text=True).strip(),hashlib.sha256(data).hexdigest())
