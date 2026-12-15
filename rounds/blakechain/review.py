"""Independent offline receipt replay. Raw records are trusted execution observations."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import sys
from audit import HERE,NAMES,PINS,check,parse,digest
from measure_chain import replay

def hashed(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()

def read(name):
    return json.loads((HERE/(name+'.json')).read_bytes())

def review(root):
    audit=read('audit')
    portable=read('portable')
    check(audit['revisions']==PINS,'pins')
    for paths in (audit['source'],portable['sources']):
        for path,sha in paths.items():check(digest(HERE/path)==sha,path)
    ordered=gzip.decompress((HERE/'assurance/oracle.bin.gz').read_bytes())
    raw=json.loads(gzip.decompress((HERE/'executions.json.gz').read_bytes()))
    check(set(raw)=={'stock','main','portable','simulated','ranks/first','ranks/mix','frames/paired'},'cases')
    expected_tests=audit['results']['stock']['tests']
    def samples(data,second,hashes):
        sequence=['stock','stock',second,second,'stock','stock',second,second,'stock']
        check(data['samples']==[[k,hashes[k]] for k in sequence],second+' control and ABBA')
    samples(audit,'main',{k:hashed(d) for k,d in audit['results'].items()})
    samples(portable,'portable',{k:hashlib.sha256(raw[k]['tests.log'].encode()).hexdigest() for k in ['stock','portable']})
    for label,files in raw.items():
        tests=parse(files['tests.log'],20)
        check(tests.keys()==expected_tests.keys(),'test identity')
        if label in ('stock','main','portable'):
            data=portable['results'] if label=='portable' else audit['results'][label]
            check(tests==data['tests'],'test counters')
            for i,n in enumerate(NAMES):
                tr=data['traces'][n]
                case,=[k for k in tests if k.endswith('::'+n)]
                check(tr['counters']==tests[case],'counters')
                v=json.loads(files[n+'.json'])
                check(tr['functions']==v['functions'] and tr['sites']==v['pcs'],'dynamic trace')
                check(v['counts']==[tr['outside'],0,2262,0] and sum(v['pcs'].values())==2262,'native')
                check(tr['native_finalize']==2262 and sum(v['counts'])==sum(v['functions'].values())==tests[case]['steps'],'length')
                blocks=ordered[2262*64*i:2262*64*(i+1)]
                check(hashlib.sha256(blocks).hexdigest()==tr['ordered_frames'],'frames')
                result=hashlib.sha256()
                for j in range(0,len(blocks),64):
                    msg=blocks[j:j+64]
                    result.update(msg)
                    result.update(hashlib.blake2s(msg).digest())
                check(result.hexdigest()==tr['trace'],'native outputs')
        else:
            data=read(label)
            for path,sha in data['src'].items():check(digest(HERE/path)==sha,path)
            check(tests==data['results']['sim'] and data['results']['stock']==expected_tests,'sim counters')
            samples(data,'sim',{k:hashed(data['results'][k]) for k in ['stock','sim']})
            with TemporaryDirectory() as tmp:
                tmp=Path(tmp)
                for n in NAMES:
                    (tmp/(n+'.json')).write_text(files[n+'.json'])
                    (tmp/(n+'.bin')).write_bytes(base64.b64decode(files[n+'.bin'],validate=True))
                rows=replay(tmp)
                check(rows==data['results']['traces'],'sim calls')
                for n,r in rows.items():
                    case,=[k for k in tests if k.endswith('::'+n)]
                    check(r['outside']+92+r['dispatches']==tests[case]['steps'],'retired steps')
        ref=next(v for k,v in tests.items() if k.endswith('::'+NAMES[0]))
        print(label,*(ref[k] for k in ['steps','gas','builtin.range_check_builtin','holes']))
    def run(*args):
        return subprocess.check_output(args,cwd=HERE)
    check(json.loads(run(sys.executable,'-B','assurance/verify.py',root))==read('assurance/proof'),'Lean and chain controls')
    for p in ('ranks/Search.lean','frames/Pair.lean'):
        run('elan','run','leanprover/lean4:v4.36.0','lean','-DwarningAsError=true',p)
    check(json.loads(run(sys.executable,'-B','ranks/check.py',root))=={'rank_endpoints':508909},'WOTS')
    print(run(sys.executable,'-B','codec/review.py',root).decode().strip())

if __name__=='__main__':
    if not __debug__:raise ValueError('enable Python assertions')
    review(Path(sys.argv[1]).resolve())
