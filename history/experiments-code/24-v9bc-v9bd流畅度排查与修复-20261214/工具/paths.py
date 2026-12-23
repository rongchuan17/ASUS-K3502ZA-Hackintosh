from point import *
m=sample()
for client in sorted(set(x[0] for x in m['clients'].values())):
 if not any(v in client for v in ['Codex','ChatGPT','WindowServer']):continue
 pid=client.split()[1].strip(',')
 print(client)
 ls=sp.run(['/usr/sbin/lsof','-nP','-p',pid,'-a','-d','txt','-Fn'],stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)
 print([Path(l[1:]).name for l in ls.stdout.splitlines() if l.startswith('n') and re.search('GPUBundles|v9mtl|v9hdr|libxe|TGL|Intel.*(bundle|dylib)|Metal.framework|ANGLE|GLESv2',l)][:30])
print(get('/usr/local/libexec/k3502za-refresh-agent','--status').decode()[:360] if False else '')
