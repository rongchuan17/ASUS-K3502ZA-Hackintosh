import postguard as g,json,subprocess,datetime
d=g.numbers(subprocess.check_output(['/usr/sbin/ioreg','-lw0'],text=True))
b=json.load(open('boot.json'))['counters']
v={k:d[k] for k in b if k in d}
assert not g.health(v,'bcs5-ctx2-q1-slot2')
print(json.dumps(dict(time=datetime.datetime.now().isoformat(),counters=v),indent=2))
