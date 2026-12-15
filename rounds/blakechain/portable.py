"""Use only existing Sierra libfuncs. Keep the original chain loops."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import json
import sys
import os
from audit import HERE, ENV, NAMES, check, digest, host, inspect
from signature import materialize

def prepare(src, out):
    with TemporaryDirectory() as temp:
        temp=Path(temp)
        subprocess.run([sys.executable,'-B',HERE/'ranks/prepare.py',src,temp/'rank'],check=True)
        subprocess.run([sys.executable,'-B',HERE/'frames/prepare.py',temp/'rank',out],check=True)
    subprocess.run(['git','apply','--no-index','-p3',HERE/'codec/codec.patch'],cwd=out,check=True)

def run(root,j,dest):
    stock=root.parent.parent/'chainstock'
    main=root.parent.parent/'chaincompiler'
    sample=[]
    ref=json.loads((HERE/'audit.json').read_text())['results']
    out=root/'portable'
    out.mkdir()
    for n in ['observe','export']:
        (out/n).symlink_to(root/'main'/n)
    with TemporaryDirectory() as tmp:
        src=Path(tmp)/'app'
        orig=Path(tmp)/'pinned'
        orig.mkdir()
        materialize(j,orig)
        prepare(orig,src)
        inputs={str(p.relative_to(src)):digest(p) for p in sorted(src.rglob('*')) if p.is_file()}
        res={}
        for name in ['stock','stock','portable','portable','stock','stock','portable','portable','stock']:
            data=inspect(root/name,orig if name=='stock' else src,j,stock if name=='stock' else main)
            check(data==res.setdefault(name,data),'counter or class instability')
            if name=='stock':
                check(data==ref['stock'],'baseline drift')
            else:
                check(data['abi']==ref['stock']['abi'] and data['entries']==ref['stock']['entries'],'interface')
                check(data['tests'].keys()==ref['stock']['tests'].keys(),'different tests')
            sample.append([name,digest(root/name/'tests.log')])
            print(name,data['traces'][NAMES[0]]['counters'],flush=True)
    with dest.open('x') as f:
        json.dump(dict(machine=host(),samples=sample,inputs=inputs,results=res['portable'],
                       sources={p:digest(HERE/p) for p in ['codec/codec.patch','ranks/prepare.py','frames/prepare.py','portable.py']}),f,sort_keys=True,indent=2)
        f.write('\n')

if __name__=='__main__':run(*(Path(x).resolve() for x in sys.argv[1:]))
