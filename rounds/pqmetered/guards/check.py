"""Compare two policy settings, including gas-sensitive programs."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
R=HERE.parents[1]
sys.path.insert(0,str(R/'falcon'))
from falcon import ENV, costs, digest, host, materialize, parse, revision, tests


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(p):
    return json.loads(p.read_bytes())


def review(d):
    check(d['compiler']['commit']=='5dc08c62ab1aa82dae189f4433342c710b54ce2e','tree')
    control=read(R/'falcon/control-one.json')
    check(d['inputs']==control['inputs'],'harness')
    check(d['fixture']==digest(R/'spanpolicy/fixtures/probe/lib.cairo'),'gas fixture')
    check(d['gas']['default']['exit']==0,'metered')
    parse(d['gas']['default']['text'],2)
    special=d['gas']['on']
    check(special['exit']!=0 and "('copy was not charged')" in special['text']
          and 'copy::insufficient - expected panic but finished successfully.' in special['text'],'gas opt-in')
    expect=costs(control['samples'][0]['vm'])
    check(d['order']==['default','on','on','default']*2,'order')
    for mode,raw in d['logs'].items():
        check(mode in ('default','on'),'mode')
        data=parse(raw,tests())
        check(data.keys()==control['samples'][0]['vm'].keys(),'test set')
        values=costs(data)
        check(values['ecdsa']==expect['ecdsa'],'ECDSA')
        for name in ('ecdsa','blake_direct','shake_direct','blake_hint','shake_hint'):
            print(mode,name,values[name])
    check(set(d['logs'])=={'default','on'},'missing result')


def run(tree, exe, repo, archive, dest):
    result=dict(compiler=revision(tree),driver=digest(exe),host=host(),order=[],logs={},gas={},
                fixture=digest(R/'spanpolicy/fixtures/probe/lib.cairo'))
    with tempfile.TemporaryDirectory() as tmp:
        result['inputs']=materialize(repo, Path(tmp), archive)
        for mode in ('default','on'):
            p=subprocess.run([exe,mode,R/'spanpolicy/fixtures'],cwd=tree,env=ENV,stdout=subprocess.PIPE,
                             text=True,stderr=subprocess.STDOUT)
            result['gas'][mode]=dict(exit=p.returncode,text=p.stdout.split("thread 'main'")[0])
        for mode in ['default','on','on','default']*2:
            print(mode,flush=True)
            raw=subprocess.check_output([exe,mode,tmp],env=ENV,cwd=tree,text=True)
            check(result['logs'].setdefault(mode,raw)==raw,'repeat changed')
            result['order'].append(mode)
    check(result['compiler']==revision(tree) and result['driver']==digest(exe),'compiler changed')
    review(result)
    with dest.open('x') as f:
        json.dump(result,f,sort_keys=True,indent=2)
        f.write('\n')


if __name__=='__main__':
    if len(sys.argv)==1:
        review(read(HERE/'receipt.json'))
    else:
        run(*(Path(s).resolve() for s in sys.argv[1:]))
