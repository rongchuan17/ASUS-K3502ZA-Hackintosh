"""Independent bounded scaling, preserving all failures from post.py."""
from lib import *
import scaling
def main():
 check(sha(f/'p104q4') and all((f/('p104q%d'%n)).is_file() for n in (1,2,4)),'binaries')
 check(not (j/'parallel').exists(),'already measured')
 save(j/'scaling-start.json',session())
 daily.e=w
 try:scaling.test(j/'parallel')
 finally:save(j/'scaling-end.json',session())
if __name__=='__main__':main()
