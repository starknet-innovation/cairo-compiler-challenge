"""Combine checked SHRiNCS images and their public inputs for a local node harness."""
from pathlib import Path
import json
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
B = HERE.parent/'blakechain'
sys.path[:0] = [str(B),str(HERE.parent/'expandedchain')]
from audit import NAMES, check, digest, ENV
from bundle import vectors, encoded
from run import prepare


def package(root, main, j, dest):
    tree = root/'merged/exports'
    d = root/'expanded-handoff'
    d.mkdir()
    prepare(tree/'check/paired',d/'src')
    args = [root/'main/export','blake2s',d/'src',d/'sierra.json',d/'casm.json']
    (d/'class.json').write_bytes(subprocess.check_output(args,cwd=main,env=ENV))
    expanded = json.loads((HERE.parent/'expandedchain/result.json').read_bytes())['results']
    refs = json.loads((B/'classes.json').read_bytes())['classes']
    combined = json.loads((HERE/'comparison.json').read_bytes())['shrincs']
    files = {'vectors.json':encoded(vectors(j)), 'SPEC.md':(B/'SPEC.md').read_bytes()}
    classes = {}
    for label in ['stock','integrated','portable','expanded','chain','rank','decoded','paired']:
        folder = d if label=='expanded' else (root/'stock' if label=='stock' else tree/label)
        if label=='expanded':
            expected = dict(**expanded['classes'],files=expanded['files'])
            tests = expanded['tests']
        elif label=='stock':
            expected = dict(sierra=refs[label]['sierra_class_hash'],compiled=refs[label]['compiled_class_hash'],
                            files=refs[label]['sha256'])
            tests = None
        else:
            expected = combined[label]
            if expected['identical']:
                tests = None
            else:
                data = json.loads((HERE/(label+'.json')).read_bytes())['results']
                tests = data['tests' if label=='integrated' else 'sim']
        hashes = json.loads(subprocess.check_output(['node',B/'hash.cjs',j,folder]))
        check(hashes=={k:expected[k] for k in hashes},label)
        for name, sha in expected['files'].items():
            check(digest(folder/name)==sha,label)
            files[label+'/'+name]=(folder/name).read_bytes()
        row = refs[label]['test_runner'] if tests is None else next(v for k,v in tests.items() if k.endswith(NAMES[0]))
        ext = label in ('chain','rank','decoded','paired')
        check(bool(json.loads((folder/'class.json').read_bytes())['unsupported'])==ext,label)
        classes[label]=dict(**hashes,sha256=expected['files'],experimental_extension_4=ext,
                            test_runner=row,compiler={'stock':'5972a12ed','expanded':'953a81ec1'}.get(label,'017d0edec'))
    files['manifest.json']=encoded(classes)
    files['README.md']=b"""Use stock for the upstream control, integrated for unchanged source,
portable for the fastest ordinary VM account and expanded for descriptor checks.
Chain, rank, decoded and paired require the proposed extension 4 and matching
constraints, pricing and allowlist. Use vectors.json with an exact supplied
transaction hash, version 3, zero caller, account as transaction account,
and signature as transaction signature. Alternatively use is_valid_signature
calldata directly. These public fixtures do not sign fresh transactions.
All counters include the test setup. No network measurements are implied.
"""
    with zipfile.ZipFile(dest,'x') as z:
        for key, data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(key),data,compress_type=zipfile.ZIP_DEFLATED)
    print(digest(dest))


if __name__=='__main__':
    package(*(Path(x).resolve() for x in sys.argv[1:]))
