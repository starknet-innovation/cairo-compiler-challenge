"""Cross-check the standalone CLI profiler against all 44 default rows."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'falcon512'))
from review import parse, require, COST

measured = HERE.parent/'measured'
runs = json.loads((measured/'matrix.json').read_bytes())['runs']
digest, = {r['sha256'] for group in runs for r in group if r['mode']=='default'}
raw = (measured/'logs'/(digest+'.gz')).read_bytes()
require(sha256(raw).hexdigest()==digest,'corrupted default log')
path = HERE/'profile.log.gz'
text = gzip.decompress(path.read_bytes()).decode()
require(COST.findall(text)==COST.findall(gzip.decompress(raw).decode()),'counters')
rows = parse(path,sha256(path.read_bytes()).hexdigest())
for case in ('full_blake_direct','full_shake_direct'):
    row = rows[case]
    p = row['profile']
    require((p['forward'],p['inverse'])==(14600,109250),'transform cost')
    print(case,p['ntt'],row['steps'],round(100*p['ntt']/row['steps'],2))
