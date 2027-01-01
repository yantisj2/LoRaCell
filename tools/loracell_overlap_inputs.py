# MIT. Shared city loads for the two-radio C overlap study.
from multiprocessing import Pool
from pathlib import Path
import sys
from loracell_moving_city import SEEDS, execute
from loracell_atak_holdout import SEEDS as EXTRA

PANEL = SEEDS + EXTRA
LEVELS = (0,5,10,20,30)
SCENES = ('route','stress')

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    folder = Path(sys.argv[1])/'city'
    folder.mkdir()
    with Pool(6) as workers:
        workers.map(execute,[(folder,s) for s in PANEL])
