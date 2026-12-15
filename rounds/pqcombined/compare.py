"""Check both groups of class artifacts against their individual receipts."""
import json
from pathlib import Path
import sys
import subprocess

HERE = Path(__file__).resolve().parent
B = HERE.parent / 'blakechain'
F = HERE.parent / 'falcon512'
sys.path[:0] = [str(B), str(F)]
from prepare_sources import prepare, check, digest
from portable import prepare as portable
sys.path.insert(0, str(F))
from workload import project, VARIANTS
from classes import build
from audit import ENV


def compare(tree, export, j, p, cache, dest):
    def rev(*args):
        return subprocess.check_output(['git', *args], cwd=tree, text=True).strip()
    check(not rev('status', '--porcelain'), 'dirty compiler')
    record = dict(tree=rev('rev-parse', 'HEAD^{tree}'), falcon={}, shrincs={})
    span = record['tree'] == 'f04e9952de3ed020ef222d54899a91405fb105bb'
    check(span or record['tree']=='d3078bb4fd62de0ad5dc6afd9ec44377bf4f45eb', 'wrong compiler')
    out = dest / 'check'
    out.mkdir(parents=True)
    prepare(out, j)
    portable(out/'source', out/'portable')
    match = json.loads((B/'classes.json').read_bytes())['classes']
    for label, src in [('integrated','source'), ('portable','portable'), ('chain','native'),
                       ('rank','ranked'), ('decoded','mix'), ('paired','paired')]:
        d = dest / label
        d.mkdir()
        inputs = [export, 'blake2s', out/src, d/'sierra.json', d/'casm.json']
        (d/'class.json').write_bytes(subprocess.check_output(inputs, cwd=tree, env=ENV))
        hashes = json.loads(subprocess.check_output(['node', B/'hash.cjs', j, d]))
        ref = match[label]
        hashes['identical'] = hashes == dict(sierra=ref['sierra_class_hash'], compiled=ref['compiled_class_hash'])
        hashes['files'] = {}
        for name, expected in ref['sha256'].items():
            hashes['files'][name] = digest(d/name)
            check((hashes['files'][name] == expected) == hashes['identical'], (label, name))
        record['shrincs'][label] = hashes
        print(label, hashes['identical'], flush=True)
    project(p, j, dest/'falcon', cache)
    if span:
        check(record['shrincs']==json.loads((HERE/'comparison.json').read_bytes())['shrincs'], 'span changed SHRiNCS')
    reference = HERE.parent/'spancopy/measured' if span else F/'ntt'
    actual = {}
    for name in VARIANTS:
        a = build(tree, dest/'falcon', dest/name, j, name)
        actual[name] = a
        record['falcon'][name] = dict(sierra=a['class_hash'], compiled=a['compiled_class_hash'])
        print(name, 'exported', flush=True)
    (dest/'falcon.json').write_text(json.dumps(actual,sort_keys=True,indent=2)+'\n')
    expected = json.loads((reference/'classes.json').read_bytes())['B']
    check(expected==actual, 'different Falcon class metadata or file SHA-256')
    return record


if __name__ == '__main__':
    *paths, scratch, receipt = map(lambda x: Path(x).resolve(), sys.argv[1:])
    result = compare(*paths, scratch)
    with receipt.open('x') as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write('\n')
