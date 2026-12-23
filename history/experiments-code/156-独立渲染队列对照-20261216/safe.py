from preflight import *
from observed import check as original
def check(name):
 original(name)
 issues=validate(json.load(open(name+'.json')))
 if issues:raise RuntimeError(issues)
