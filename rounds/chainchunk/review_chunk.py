"""Replay recorded traces, the arithmetic proof and optionally the full node package."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from capture_chunk import (B, FILES, HERE, ID, NAMES, PACK, PINS, check, digest,
                           parse, read, validate)


def proof(out):
    common = ['elan','run','leanprover/lean4:v4.36.0','lean','-DwarningAsError=true']
    for p, count in [(B/'assurance/Chain.lean',8), (HERE/'Chunk.lean',7)]:
        text = subprocess.check_output([*common,'-R',p.parent,'-o',out/(p.stem+'.olean'),p],
                                       env=dict(os.environ, LEAN_PATH=str(out)),text=True)
        check('sorryAx' not in text and text.count('depends on axioms') == count, p.name)


def review():
    report = read(HERE/'results.json')
    classes = read(HERE/'classes.json')
    check(report['compiler']=='ac82ce2902495d33c6eabc4f0b6adadf30314fce', 'compiler')
    check(report['stock']==PINS['stock'], 'upstream')
    check(report['generator']==digest(HERE/'prepare.py') and
          report['packed_generator']==digest(PACK/'prepare.py'), 'generator')
    raw = json.loads(gzip.decompress((HERE/'observations.json.gz').read_bytes()))
    reference = read(B/'audit.json')['results']['stock']
    samples = []
    for arm in 'AABBAABBAACCAACCA':
        name = dict(A='stock',B='chunk',C='packed')[arm]
        data = base64.b64decode(raw[name]['tests.log'],validate=True)
        samples.append([arm,hashlib.sha256(data).hexdigest()])
    check(report['samples']==samples,'order or digest')
    for name in ('stock','chunk','packed'):
        cls = classes[name]
        with TemporaryDirectory() as t:
            out = Path(t)
            for f in FILES:
                (out/f).write_bytes(base64.b64decode(raw[name][f],validate=True))
            result = validate(out)
            check(result==report['results'][name],name)
            check(result['tests'].keys()==reference['tests'].keys(),'suite')
            check(cls['test_runner']==result['traces'][NAMES[0]]['counters'],'runner')
            if name == 'stock':
                check(result['tests']==reference['tests'],'stock')
                continue
            rec = report[name]
            check(cls['compiler']==report['compiler'] and cls['sha256']==rec['files'],'class')
            check(all(cls[k]==v for k,v in rec['classes'].items()),'class hashes')
            check(rec['unsupported'].startswith('Libfunc '+ID+' is not allowed'), 'policy')
            data = base64.b64decode(raw[name]['boundaries.log'],validate=True)
            check(hashlib.sha256(data).hexdigest()==rec['boundaries']['log'], 'boundary log')
            rows = parse(data.decode(),176)
            check(all('sdk_shrincs_golf::hash::blake2s::boundary_'+str(i) in rows
                      for i in range(156)), 'boundary cases')
            adv = read(HERE/'adversarial'/(name+'.json'))
            check(adv['casm']==rec['files']['casm.json'], 'witness artifact')
            for path, sha in adv['sources'].items():
                check(digest(HERE/'adversarial'/path)==sha,'driver')
            check(adv['counts']['honest']==15 and len(adv['counts'])==7 and
                  sum(adv['counts'].values())==285, 'VM coverage')
            check(sum(adv['checker_rejections'].values())==270, 'mutation coverage')
            print(name,cls['test_runner'])
    with TemporaryDirectory() as t:
        proof(Path(t))
    if len(sys.argv)>1:
        with ZipFile(sys.argv[1]) as z:
            check(z.testzip() is None and json.loads(z.read('classes.json'))==classes,'archive')
            for key,record in classes.items():
                for fname,sha in record['sha256'].items():
                    check(hashlib.sha256(z.read(key+'/'+fname)).hexdigest()==sha,key)
    print('Trace, boundary, class binding and proof checks passed.')


if __name__=='__main__':
    review()
