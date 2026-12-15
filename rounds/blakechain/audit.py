"""Replay the standard runner and inspect retired instructions on four accepted inputs."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'flow'))
from measure import ENV, host, digest, parse
from signature import materialize, PIN

NAMES=['validate_blake2s_invoke_with_the_reference_signature',
       *('verify_blake2s_message_'+x for x in ['one','five','eight'])]
PINS={'stock':'5972a12ede7ef3e197da187f10c5ff20ca47278b',
      'main':'953a81ec181d48684dd4ba1b85e6357a47274213'}

def check(cond, msg):
    if not cond:
        raise ValueError(msg)

def inspect(out, source, jezero, tree):
    def run(*args):
        return subprocess.check_output(args,env=ENV,cwd=tree,text=True)
    text=run(out/'observe','blake2s',source,'--starknet','',out)
    tests=parse(text,20)
    (out/'tests.log').write_text(text)
    cls=run(out/'export','blake2s',source,out/'sierra.json',out/'casm.json')
    (out/'class.json').write_text(cls)
    hashes=json.loads(run('node',HERE/'hash.cjs',jezero,out))
    refs=gzip.decompress((HERE/'assurance/oracle.bin.gz').read_bytes())
    size=2262*64
    check(len(refs)==4*size,'oracle size')
    rows={}
    for i,name in enumerate(NAMES):
        case,=[k for k in tests if k.endswith('::'+name)]
        row=tests[case]
        data=json.loads((out/(name+'.json')).read_text())
        raw=(out/(name+'.bin')).read_bytes()
        check(len(raw)==2262*96,'incomplete trace')
        frame=bytearray()
        for j in range(0,len(raw),96):
            msg=raw[j:j+64]
            check(hashlib.blake2s(msg).digest()==raw[j+64:j+96],f'{case}, compression {j//96}')
            frame.extend(msg)
        check(frame==refs[i*size:(i+1)*size], 'ordered frames differ')
        check(data['counts']==[row['steps']-2262,0,2262,0], 'unexpected retired opcode count')
        check(sum(data['functions'].values())==row['steps']==sum(data['counts']), 'step attribution')
        check(sum(data['pcs'].values())==2262,'native count')
        rows[name]=dict(counters=row,native_finalize=2262,outside=row['steps']-2262,
                        ordered_frames=hashlib.sha256(frame).hexdigest(),trace=digest(out/(name+'.bin')),
                        sites=data['pcs'],functions=data['functions'])
    info=json.loads(cls)
    check(info['unsupported'] is None,'stock compatibility')
    return dict(classes=hashes,files={k:digest(out/k) for k in ['sierra.json','casm.json']},
                abi=info['abi'],entries=info['entries'],tests=tests,traces=rows)

def main():
    p=argparse.ArgumentParser()
    for key in ['jezero','work','dest']:
        p.add_argument(key,type=Path)
    args=p.parse_args()
    root=args.work.resolve()
    jezero=args.jezero.resolve()
    trees=dict(stock=root.parent.parent/'chainstock',main=root.parent.parent/'chaincompiler')
    outputs={}
    samples=[]
    with TemporaryDirectory() as tmp:
        source=Path(tmp)
        inputs=materialize(jezero,source)
        for arm,tree in trees.items():
            check(subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()==PINS[arm],arm)
            check(not subprocess.check_output(['git','status','--porcelain'],cwd=tree),arm+' dirty')
        for arm in ('stock','stock','main','main','stock','stock','main','main','stock'):
            r=inspect(root/arm,source,jezero,trees[arm])
            check(outputs.setdefault(arm,r)==r,'unstable '+arm)
            samples.append([arm,hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()])
            print(arm,r['traces'][NAMES[0]]['counters'],flush=True)
    for field in ('abi','entries'):
        check(outputs['stock'][field]==outputs['main'][field],field)
    receipt=dict(revisions=PINS,jezero=PIN,inputs=inputs,machine=host(),samples=samples,
                 drivers={arm:{k:digest(root/arm/k) for k in ('observe','export','libs.json')} for arm in trees},
                 source={k:digest(HERE/k) for k in ('trace.rs','link_audit.py','audit.py','hash.cjs','assurance/oracle.bin.gz')},
                 results=outputs)
    with args.dest.open('x') as f:
        json.dump(receipt,f,indent=2,sort_keys=True)
        f.write('\n')
if __name__=='__main__':
    main()
