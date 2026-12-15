"""Resource experiment for the proposed extension. No production VM or gas schedule assumed."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
from audit import NAMES, HERE, ENV, check, digest, parse, host
from assurance.checked import Call, Pointer, relation

def replay(folder):
    names = {}
    oracle = gzip.decompress((HERE/'assurance/oracle.bin.gz').read_bytes())
    for i,name in enumerate(NAMES):
        data=json.loads((folder/(name+'.json')).read_text())
        raw=(folder/(name+'.bin')).read_bytes()
        check(len(raw)==92*96,'expected exactly 92 singles')
        recs=[]
        for j in range(0,len(raw),96):
            frame=raw[j:j+64]
            check(hashlib.blake2s(frame).digest()==raw[j+64:j+96],'native compression')
            recs.append(frame)
        ordered=[]
        cursor=0
        n=0
        empty=0
        for r in data['calls']:
            k=r['before']
            check(cursor<=k<=len(recs),'call order')
            ordered.extend(recs[cursor:k])
            cursor=k
            inst=int(r['instruction'],16)
            flags=(inst>>48)&0x7fff
            check(inst>>63==4 and flags&~31==0x800 and ((flags>>2)&7) in (2,4),'encoding')
            rows=tuple(tuple(r['rows'][j:j+10]) for j in range(0,len(r['rows']),10))
            # The simulator checks the segment before relocation. Here offsets are relocated.
            call=Call(tuple(r['descriptor']),rows,Pointer(0,r['start']),Pointer(0,r['end']),Pointer(0,r['out']))
            w=relation(call)
            check(w.output==tuple(r['value']),'output')
            n+=len(w.steps)
            empty+=int(not w.steps)
            ordered.extend(struct.pack('<16I',*s.frame) for s in w.steps)
        ordered.extend(recs[cursor:])
        check(n==2170 and len(ordered)==2262,'exact compression count')
        check(b''.join(ordered)==oracle[i*2262*64:(i+1)*2262*64],'wrong frame sequence')
        check(data['counts'][1:]==[0,92,0,len(data['calls'])],'unexpected instructions')
        check(sum(data['functions'].values())==sum(data['counts']),'trace lengths')
        names[name]=dict(chain_steps=n,dispatches=len(data['calls']),zero_length=empty,
                         outside=sum(data['counts'])-len(data['calls'])-92,
                         ordered_frames=hashlib.sha256(b''.join(ordered)).hexdigest(),
                         calls=digest(folder/(name+'.json')),functions=data['functions'])
    return names

def measure(root,jezero,baseline,src,out,compiler,simtree,exporter):
    src=src.resolve()
    main=json.loads((HERE/'audit.json').read_text())
    check(digest(HERE/'assurance/oracle.bin.gz')==main['source']['assurance/oracle.bin.gz'],'oracle')
    def run(*cmd,cwd):
        return subprocess.check_output(cmd,text=True,env=ENV,cwd=cwd)
    ext=out/'classes'
    ext.mkdir(parents=True)
    cls=run(exporter,'blake2s',src,ext/'sierra.json',ext/'casm.json',cwd=compiler)
    (ext/'class.json').write_text(cls)
    meta=json.loads(cls)
    check('blake2s_chain' in meta['unsupported'],'unexpected default network compatibility')
    check(meta['abi']==main['results']['stock']['abi'],'ABI')
    selectors=lambda row:{k:[x['selector'] for x in v] for k,v in row['entries'].items()}
    check(selectors(meta)==selectors(main['results']['stock']),'entry selectors')
    hashes=json.loads(run('node',HERE/'hash.cjs',jezero,ext,cwd=compiler))
    print(hashes,flush=True)
    arms={'stock':(root/'stock',root/'source',baseline),'sim':(root/'sim',src,simtree)}
    results={}
    samples=[]
    for label in ['stock','stock','sim','sim','stock','stock','sim','sim','stock']:
        binfolder,source,tree=arms[label]
        work=out/label
        work.mkdir(exist_ok=True)
        text=run(binfolder/'observe','blake2s',source,'--starknet','',work,cwd=tree)
        (work/'tests.log').write_text(text)
        tests=parse(text,20)
        if label=='stock':
            check(tests==main['results']['stock']['tests'],'stock counters')
        else:
            check(set(tests)==set(main['results']['stock']['tests']),'test cases')
            traces=replay(work)
            for name,r in traces.items():
                case,=[k for k in tests if k.endswith('::'+name)]
                check(tests[case]['steps']==r['outside']+r['dispatches']+92,'steps')
                check(r['ordered_frames']==main['results']['stock']['traces'][name]['ordered_frames'],'baseline')
            check(results.setdefault('traces',traces)==traces,'nondeterminism')
        check(results.setdefault(label,tests)==tests,'test instability')
        samples.append([label,hashlib.sha256(json.dumps(tests,sort_keys=True).encode()).hexdigest()])
        print(label,next(v for k,v in tests.items() if k.endswith(NAMES[0])),flush=True)
    return dict(machine=host(),classes=hashes,files={k:digest(ext/k) for k in ('sierra.json','casm.json')},
                inputs={str(k.relative_to(src)):digest(k) for k in sorted(src.rglob('*')) if k.is_file()},
                src={k:digest(HERE/k) for k in ['measure_chain.py','native.patch','audit.json','simulator/prepare.py',
                    'simulator/chain.rs','simulator/link_sim.py','assurance/checked.py','SPEC.md']},
                binaries={k:digest(v[0]/'observe') for k,v in arms.items()},exporter=digest(exporter),
                default_rejection=meta['unsupported'],samples=samples,results=results)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ['root','jezero','destination']:
        parser.add_argument(key,type=Path)
    parser.add_argument('--input',default='native')
    parser.add_argument('--label',default='firstrun')
    args=parser.parse_args()
    root=args.root.resolve()
    workspace=root.parent.parent
    result=measure(root,args.jezero.resolve(),workspace/'chainstock',root/args.input,root/args.label,
                   workspace/'chaincasm',root/'adapter/client',root/'extension/export')
    with args.destination.open('x') as f:
        json.dump(result,f,sort_keys=True,indent=2)
        f.write('\n')
