"""Collect complete application observations against the unmodified stock verifier."""
from pathlib import Path
import sys
import json
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
B = HERE.parent/'blakechain'
import portable
sys.path[:0]=[str(B),str(HERE.parent/'rankfusion')]
from audit import NAMES, digest, inspect, check, host
from measure_chain import measure
from prepare import prepare as rank


def read(p):
    return json.loads(p.read_bytes())


def manifest(p):
    return {str(f.relative_to(p)):digest(f) for f in sorted(p.rglob('*')) if f.is_file()}


def inputs(root, temp):
    paired = read(B/'frames/paired.json')
    check(manifest(root/'paired')==paired['inputs'],'paired inputs')
    app=temp/'frames'
    shutil.copytree(root/'paired',app)
    subprocess.run(['git','apply','--no-index',HERE/'frames.patch'],cwd=app,check=True)
    rank(app,temp/'both')
    portable.prepare(temp/'both',temp/'ordinary')
    portable.prepare(app,temp/'ordinary_frames')


def run(root, jezero, temp, receipts):
    inputs(root,temp)
    receipts.mkdir(exist_ok=True)
    w=root.parent.parent
    stock=read(B/'audit.json')['results']['stock']
    for label in ('both','frames','ordinary','ordinary_frames'):
        app=temp/label
        out=temp/(label+'-out')
        if label in ('frames','both'):
            data=measure(root,jezero,w/'chainstock',app,out,w/'chaincasm',
                         root/'adapter/client',root/'extension/export')
            ext=out/'classes'
        else:
            out.mkdir()
            for n in ['observe','export']:
                (out/n).symlink_to(root/'main'/n)
            ext=out
            results={}
            samples=[]
            for arm in 'AABBAABBA':
                path=out if arm=='B' else temp/'control'
                if not path.exists():
                    path.mkdir()
                    for n in ['observe','export']:
                        (path/n).symlink_to(root/'stock'/n)
                rec=inspect(path,app if arm=='B' else root/'source',jezero,
                            w/('chaincompiler' if arm=='B' else 'chainstock'))
                check(rec==results.setdefault(arm,rec),'instability')
                if arm=='A':
                    check(rec==stock,'stock drift')
                else:
                    check(rec['abi']==stock['abi'] and rec['entries']==stock['entries'],'account ABI')
                    check(rec['tests'].keys()==stock['tests'].keys(),'control cases')
                samples.append([arm,digest(path/'tests.log')])
                print(label,arm,rec['traces'][NAMES[0]]['counters'],flush=True)
            rec=results['B']
            data=dict(machine=host(),classes=rec['classes'],files=rec['files'],inputs=manifest(app),
                      results=rec,samples=samples)
        meta=read(ext/'class.json')
        data['sizes']=dict(sierra=meta['sierra'],casm=meta['bytecode'])
        data['source']={f:digest(HERE/f) for f in ['frames.patch','portable.py','../rankfusion/prepare.py']}
        with (receipts/(label+'.json')).open('x') as f:
            json.dump(data,f,sort_keys=True,indent=2)
            f.write('\n')


if __name__=='__main__':
    run(*(Path(x).resolve() for x in sys.argv[1:]))
