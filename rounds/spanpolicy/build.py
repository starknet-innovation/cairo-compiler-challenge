from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'identity'), str(HERE.parent/'regions/contracts')]
from driver import cli
sys.path.insert(0,str(HERE.parent/"regions/contracts"))
from link import link

if __name__=='__main__':
    tree, out = [Path(t).resolve() for t in sys.argv[1:]]
    out.mkdir(parents=True,exist_ok=True)
    cli(tree,out/'test',True)
    link(tree,out/'export',driver=HERE/'export.rs')
