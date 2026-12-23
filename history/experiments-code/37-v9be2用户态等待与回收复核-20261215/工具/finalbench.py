from rcs import *
import speed,sys
speed.versions.clear()
speed.versions.update({'417':current,'425':dst,'426':fast})
speed.prefix='r26-'+speed.prefix
if 'report' not in sys.argv:speed.test()
speed.summarize()
