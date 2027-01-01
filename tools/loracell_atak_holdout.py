# MIT. Secondary check of the selected policy on new traffic and RF seeds.
from multiprocessing import Pool
from pathlib import Path
import sys

from loracell_moving_city import execute
from loracell_rapid import run as original
from loracell_atak_burst import run as refined

SEEDS = (61501,61502,61503,61504)


def compare(job):
    root,v,scene,s = job
    original((root,v,scene,s))
    refined((root,v,'edge',scene,s,False))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    root = Path(sys.argv[1])
    for folder in ('city','B','C','edge-B','edge-C'):
        (root/folder).mkdir()
    with Pool(4) as p:
        p.map(execute,[(root/'city',s) for s in SEEDS])
        p.map(compare,[(root,v,x,s) for s in SEEDS for v in 'BC' for x in ('route','stress')],chunksize=1)
