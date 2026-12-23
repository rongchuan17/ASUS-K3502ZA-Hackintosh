from side import side,checked
s=checked()
if s['thermal']['temp']>86 or s['mode']['high_pri_credits']!=16:raise SystemExit('cool down first')
side('side-repeat',['quiet','heavy','heavy','heavy'])
