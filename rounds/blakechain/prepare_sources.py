"""Reconstruct every BLAKE2s account experiment from a pinned Jezero checkout."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

from audit import HERE, digest, check
from signature import materialize

def prepare(root,jezero):
    root.mkdir(parents=True,exist_ok=True)
    source=root/'source'
    source.mkdir()
    materialize(jezero,source)
    native=root/'native'
    shutil.copytree(source,native)
    subprocess.run(['patch','-s','-p2','-i',HERE/'native.patch'],cwd=native,check=True)
    combo=root/'combined'
    shutil.copytree(native,combo)
    subprocess.run(['patch','-s','-p3','-i',HERE/'codec/codec.patch'],cwd=combo,check=True)
    for src,dst,tool in [('native','ranked','ranks'),('combined','mix','ranks'),('mix','paired','frames')]:
        subprocess.run([sys.executable,'-B',HERE/tool/'prepare.py',root/src,root/dst],check=True)
    for name,receipt in [('source','audit'),('native','simulated'),('ranked','ranks/first'),
                         ('mix','ranks/mix'),('paired','frames/paired')]:
        tree=root/name
        recorded=json.loads((HERE/(receipt+'.json')).read_bytes())['inputs']
        observed={str(f.relative_to(tree)):digest(f) for f in tree.rglob('*') if f.is_file()}
        check(recorded==observed,name+' input digest mismatch')
        print(name,len(observed),'pinned files')

if __name__=='__main__':prepare(*(Path(x).resolve() for x in sys.argv[1:]))
