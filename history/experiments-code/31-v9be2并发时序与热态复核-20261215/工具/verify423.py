"""Check the measured configuration, version and regression contracts before archiving."""
from context import *
import hashlib
def data(path):
 with path.open() as f:return list(csv.DictReader(f))
