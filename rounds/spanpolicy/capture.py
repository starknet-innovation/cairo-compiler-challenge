"""Validate an opt-in on real programs and two intentional distinctions in gas behavior."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'flow'))
from measure import COST, ENV, parse, digest, host

REFS = dict(default=HERE.parent/'falcon512/ntt',on=HERE.parent/'spancopy/measured')


def check(ok, desc):
    if not ok:
        raise ValueError(desc)


def read(path):
    return json.loads(path.read_bytes())


def probes(text):
    check('test result: ok. 44 passed; 0 failed; 0 ignored; 23 filtered out;' in text,'probe count')
    rows = {name:(int(gas),int(steps),int(holes),json.loads('{'+builtins+'}'),json.loads('{'+calls+'}'))
            for name,gas,steps,holes,builtins,calls in COST.findall(text)}
    check(len(rows)==44 and all(name.startswith('probe::') for name in rows),'probe identities')
    return rows


def reference(base):
    row=read(base/'capture.json')['runs']['one'][1]
    f=base/row['file']
    if not f.exists():
        f=HERE.parent/'falcon512/logs'/(row['sha256']+'.gz')
    check(digest(f)==row['sha256'],'reference log')
    return probes(gzip.decompress(f.read_bytes()).decode())


def capture(tree, tools, src, dest):
    env=dict(ENV, RUST_MIN_STACK='67108864')
    def cmd(*args):
        return subprocess.check_output(args,cwd=tree,env=env,text=True)
    actual={str(p.relative_to(src)):digest(p) for p in src.rglob('*') if p.is_file()}
    check(actual==read(REFS['on']/'capture.json')['inputs'],'fixture changed')
    result=dict(host=host(), sources={k:digest(HERE/k) for k in ['export.rs','fixtures/probe/lib.cairo','capture.py']},
                tools={k:digest(tools/k) for k in ['export','test']}, classes={}, gas={}, runs=[])
    for mode,base in REFS.items():
        log=subprocess.run([tools/'test',mode,HERE/'fixtures'],cwd=tree,env=env,text=True,
                           stderr=subprocess.STDOUT,stdout=subprocess.PIPE)
        if mode=='default':
            check(log.returncode==0,'gas default')
            parse(log.stdout,2)
        else:
            check(log.returncode!=0 and "('copy was not charged')" in log.stdout and
                  'copy::insufficient - expected panic but finished successfully.' in log.stdout,'gas on')
        result['gas'][mode]=log.stdout.split("thread 'main'")[0]
        result['classes'][mode]={}
        for variant,ref in read(base/'classes.json')['B'].items():
            print(mode, variant,flush=True)
            si=tools/(mode+variant+'.sierra.json')
            ca=tools/(mode+variant+'.casm.json')
            cmd(tools/'export',mode,src/'account',ref['path'],si)
            cmd(tree/'target/release/starknet-sierra-compile',si,ca)
            row={'sierra_sha256':digest(si),'casm_sha256':digest(ca)}
            check(all(ref[k]==v for k,v in row.items()),(mode,variant,row))
            result['classes'][mode][variant]=row
    for mode in ['default','on','on','default']*2:
        print(mode,'full',flush=True)
        raw=cmd(tools/'test',mode,src/'test','--starknet','probe::')
        data=probes(raw)
        check(data==reference(REFS[mode]),'unexpected resource delta')
        result['runs'].append([mode,sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()])
    with dest.open('x') as f:
        json.dump(result,f,sort_keys=True,indent=2)
        f.write('\n')


if __name__=='__main__':
    capture(*(Path(x).resolve() for x in sys.argv[1:]))
