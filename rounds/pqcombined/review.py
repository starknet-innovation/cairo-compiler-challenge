"""Check the recorded comparisons without changing the official stage judge."""
from pathlib import Path
import sys
from hashlib import sha256
import json

HERE = Path(__file__).resolve().parent
B = HERE.parent/'blakechain'
sys.path.insert(0, str(HERE.parent/'falcon'))
import falcon


def read(path):
    return json.loads(path.read_bytes())


def check(condition, why):
    if not condition:
        raise ValueError(why)


def stages(name, tree):
    a, b = (read(HERE/(name+'-'+n+'.json')) for n in ('one','two'))
    for key in ('revisions','samples','inputs','local'):
        check(a[key] == b[key], 'stage drift '+key)
    check(a['revisions']['A']['commit']=='5972a12ede7ef3e197da187f10c5ff20ca47278b', 'stock pin')
    check(a['revisions']['B']['tree']==tree,'candidate tree')
    costs = falcon.review(a)
    check(costs['A']==falcon.costs(read(falcon.HERE/'control-one.json')['samples'][0]['vm']), 'stock')
    check(costs['A']['ecdsa']==costs['B']['ecdsa'],'ECDSA')
    return costs


def check_chain(data):
    baseline = read(B/'audit.json')['results']['stock']
    for label, old in [('integrated','audit'),('chain','simulated'),('rank','ranks/first')]:
        x = read(HERE/(label+'.json'))
        ref = data['shrincs'][label]
        check(x['classes']=={k:ref[k] for k in ('sierra','compiled')} and x['files']==ref['files'], label)
        rec = read(B/(old+'.json'))
        plain = label=='integrated'
        new = x['results']['tests' if plain else 'sim']
        prev = rec['results']['main']['tests'] if plain else rec['results']['sim']
        check(new.keys()==prev.keys()==baseline['tests'].keys(), 'test drift')
        for name, trace in x['results']['traces'].items():
            check(trace['ordered_frames']==baseline['traces'][name]['ordered_frames'], 'trace')
        for (arm, sample), expected in zip(x['samples'], 'AABBAABBA', strict=True):
            costs = baseline['tests'] if expected=='A' else new
            if plain:
                check(arm==expected and sample==costs,'counter drift')
            else:
                check(arm==('stock' if expected=='A' else 'sim'),'order')
                check(sample==sha256(json.dumps(costs,sort_keys=True).encode()).hexdigest(),'digest')
        k, = [k for k in new if k.endswith('validate_blake2s_invoke_with_the_reference_signature')]
        print(label, new[k])
        delta = {i:prev[k][i]-v for i,v in new[k].items() if v!=prev[k][i]}
        check(delta=={'steps':41,'gas':7500,'builtin.range_check_builtin':20},'unexpected change')
    original = read(B/'classes.json')['classes']
    for label in ('portable','decoded','paired'):
        item = data['shrincs'][label]
        check(item['identical'] and item['files']==original[label]['sha256'], label)


def main():
    first = read(HERE/'comparison.json')
    check_chain(first)
    last = read(HERE/'span-comparison.json')
    check(last['shrincs']==first['shrincs'],'span affects SHRiNCS')
    for data, reference in [(first,'falcon512/ntt'),(last,'spancopy/measured')]:
        ref = read(HERE.parent/reference/'classes.json')['B']
        check(data['falcon']=={k:dict(sierra=v['class_hash'],compiled=v['compiled_class_hash'])
                               for k,v in ref.items()},'Falcon class')
    before, after = stages('stage',first['tree']), stages('span',last['tree'])
    for case in ('blake_hint','shake_hint','ecdsa'):
        check(before['B'][case]==after['B'][case],case)
    for case in ('blake_direct','shake_direct'):
        row = before['B'][case]
        d = {k:v-after['B'][case][k] for k,v in row.items() if v!=after['B'][case][k]}
        check(d==dict(steps=7710,gas=806910,**{'builtin.range_check_builtin':513}), case)


if __name__=='__main__':
    main()
