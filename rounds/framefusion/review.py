"""Offline trace checks. The captures are observations, not machine semantics."""
from pathlib import Path
import base64
import gzip
from hashlib import sha256, blake2s
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory

from capture import B, HERE, NAMES, check, digest, inputs, manifest, read
from audit import parse
from measure_chain import replay

LABELS = ('both','frames','ordinary','ordinary_frames')
EVIDENCE = HERE/'observations.json.gz'


def pack(root):
    data = {}
    for name in LABELS:
        folder=root/(name+'-out')
        if not name.startswith('ordinary'):
            folder=folder/'sim'
        files = ['tests.log',*(v+s for s in ('.json','.bin') for v in NAMES)]
        data[name]={k:base64.b64encode((folder/k).read_bytes()).decode() for k in files}
    with EVIDENCE.open('xb') as f:
        f.write(gzip.compress(json.dumps(data,sort_keys=True).encode(),mtime=0))


def prove(tmp):
    cmd = ['elan','run','leanprover/lean4:v4.36.0','lean','-DwarningAsError=true']
    env = dict(os.environ, LEAN_PATH=str(tmp))
    for path in (B/'assurance/Chain.lean', HERE/'Frames.lean'):
        args = ['-R',path.parent,'-o',tmp/(path.stem+'.olean'),path]
        log = subprocess.check_output([*cmd,*args],env=env,text=True)
        check('sorryAx' not in log and log.count('depends on axioms')>=8,path.name)


def run(tmp):
    stock=read(B/'audit.json')['results']['stock']
    expected=gzip.decompress((B/'assurance/oracle.bin.gz').read_bytes())
    raw=json.loads(gzip.decompress(EVIDENCE.read_bytes()))
    check(set(raw)==set(LABELS),'arms')
    prove(tmp)
    for label in LABELS:
        data=read(HERE/(label+'.json'))
        for name,sha in data['source'].items():
            check(digest(HERE/name)==sha,name)
        folder=tmp/label
        folder.mkdir()
        for name,b64 in raw[label].items():
            check(name in ['tests.log',*(v+s for s in ('.json','.bin') for v in NAMES)], name)
            (folder/name).write_bytes(base64.b64decode(b64,validate=True))
        tests=parse((folder/'tests.log').read_text(),20)
        native=label.startswith('ordinary')
        row=data['results']
        check(tests==row['tests' if native else 'sim'] and tests.keys()==stock['tests'].keys(),'tests')
        check(set(row['traces'])==set(NAMES),'trace set')
        if native:
            check(row['abi']==stock['abi'] and row['entries']==stock['entries'],'ABI')
            for i,n in enumerate(NAMES):
                v=read(folder/(n+'.json'))
                tr=row['traces'][n]
                case,=[k for k in tests if k.endswith('::'+n)]
                count=tests[case]['steps']
                check(tr['counters']==tests[case] and tr['functions']==v['functions'],'counts')
                check(v['counts']==[count-2262,0,2262,0] and sum(v['functions'].values())==count,'opcodes')
                check(sum(v['pcs'].values())==2262 and v['pcs']==tr['sites'],'sites')
                buf=(folder/(n+'.bin')).read_bytes()
                check(len(buf)==2262*96 and sha256(buf).hexdigest()==tr['trace'],'raw frames')
                for j in range(2262):
                    start=(i*2262+j)*64
                    block=expected[start:start+64]
                    check(buf[j*96:(j+1)*96]==block+blake2s(block).digest(),(n,j))
        else:
            check(replay(folder)==row['traces'] and stock['tests']==row['stock'],'replay')
            for n,tr in row['traces'].items():
                case,=[k for k in tests if k.endswith('::'+n)]
                check(tests[case]['steps']==tr['outside']+tr['dispatches']+92,'accounting')
        for (arm,sha),want in zip(data['samples'],'AABBAABBA',strict=True):
            if native:
                check(arm==want and sha==data['samples'][0 if want=='A' else 2][1],'native samples')
                if want=='B':
                    check(sha==digest(folder/'tests.log'),'test digest')
            else:
                check(arm==('stock' if want=='A' else 'sim'),'order')
                check(sha==sha256(json.dumps(row[arm],sort_keys=True).encode()).hexdigest(),'repetition')
        print(label, next(v for k,v in tests.items() if k.endswith(NAMES[0])))


if __name__=='__main__':
    if len(sys.argv)==2:
        pack(Path(sys.argv[1]))
    with TemporaryDirectory() as t:
        run(Path(t))
