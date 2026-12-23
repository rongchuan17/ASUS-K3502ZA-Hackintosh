import contextlib,sys
from arrival import *
from boundary import examine
from upstream import examine as upstream
from budget import timeline
with open(tag+'.arrival','w') as f,contextlib.redirect_stdout(f):profile();paired()
with open(tag+'.boundary','w') as f,contextlib.redirect_stdout(f):examine()
with open(tag+'.upstream','w') as f,contextlib.redirect_stdout(f):upstream()
with open(tag+'.reverse','w') as f,contextlib.redirect_stdout(f):forward();reverse()
