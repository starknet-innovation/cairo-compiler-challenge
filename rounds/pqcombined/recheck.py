"""Resume file comparisons if the isolated export was finished second."""
from pathlib import Path
import sys
import json
import subprocess
from compare import HERE, B, check, digest, VARIANTS


def resume(tree, root, j):
    pin = subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=tree,text=True).strip()
    check(pin=='f04e9952de3ed020ef222d54899a91405fb105bb','tree')
    result = dict(tree=pin, shrincs={}, falcon={})
    prior = json.loads((HERE/'comparison.json').read_bytes())
    for label, ref in prior['shrincs'].items():
        d = root/label
        hashes = json.loads(subprocess.check_output(['node',B/'hash.cjs',j,d]))
        hashes['files'] = {key:digest(d/key) for key in ref['files']}
        hashes['identical'] = ref['identical']
        check(hashes==ref,label)
        result['shrincs'][label]=hashes
    actual = json.loads((root/'falcon.json').read_bytes())
    expected = json.loads((HERE.parent/'spancopy/measured/classes.json').read_bytes())['B']
    check(actual==expected,'Falcon metadata')
    for name in VARIANTS:
        a=actual[name]
        for suffix, field in [('contract_class','sierra_sha256'),('compiled_contract_class','casm_sha256')]:
            check(digest(root/name/f'{name}.{suffix}.json')==a[field],(name,suffix))
        result['falcon'][name]=dict(sierra=a['class_hash'],compiled=a['compiled_class_hash'])
    return result


if __name__=='__main__':
    data = resume(*(Path(x).resolve() for x in sys.argv[1:]))
    with (HERE/'span-comparison.json').open('x') as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write('\n')
