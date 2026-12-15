"""Build the unmodified Falcon test driver with the current cairo-test libraries."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'regions/contracts'))
from link import link

if __name__ == '__main__':
    for tree in map(lambda x: Path(x).resolve(), sys.argv[1:]):
        link(tree, tree.with_name(tree.name+'-falcon'), driver=HERE.parent/'falcon/falcon.rs')
