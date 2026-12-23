from preflight import *
with open(sys.argv[1]+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q5-slot3-gt1-q6-q7')
d=json.load(open(sys.argv[1]+'.json'))
print(d['time'],rc,validate(d),d['q7']['display']['end'])
