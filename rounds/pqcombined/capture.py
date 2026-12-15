"""Repeat the original stock and integrated benchmark for the changed classes."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE.parent/'blakechain'
sys.path.insert(0, str(B))
from audit import inspect, check, NAMES, host, parse, ENV, digest
from measure_chain import measure
import subprocess


def native(root, jezero, stock, candidate, exporter):
    out = root/'original'
    out.mkdir()
    for binary in ('observe', 'export'):
        (out/binary).symlink_to(exporter.parent/binary)
    main = json.loads((B/'audit.json').read_text())['results']['stock']
    sample = []
    result = None
    for arm in 'AABBAABBA':
        if arm == 'A':
            text = subprocess.check_output([root/'stock/observe','blake2s',root/'source',
                                            '--starknet','',out], cwd=stock, env=ENV, text=True)
            tests = parse(text, 20)
            check(tests == main['tests'], 'stock')
        else:
            row = inspect(out, root/'source', jezero, candidate)
            if result is None:
                result = row
            check(row == result and row['abi']==main['abi'], 'non-determinism or ABI drift')
            selectors = lambda r: {k:[x['selector'] for x in arr] for k,arr in r['entries'].items()}
            check(selectors(row)==selectors(main), 'selector mismatch')
            tests = row['tests']
            check(tests.keys()==main['tests'].keys(), 'test drift')
        sample.append([arm,tests])
        print(arm,next(v for k,v in tests.items() if k.endswith(NAMES[0])),flush=True)
    return dict(samples=sample, machine=host(), results=result, classes=result['classes'], files=result['files'])


def run(root, j, stock, candidate, stock_tools, exporter, receipts):
    src = root/'exports/check'
    (root/'stock').symlink_to(stock_tools, target_is_directory=True)
    (root/'source').symlink_to(src/'source', target_is_directory=True)
    data = json.loads((receipts/'comparison.json').read_text())
    for label, program in [('integrated','source'),('chain','native'),('rank','ranked')]:
        ref = data['shrincs'][label]
        check(not ref['identical'], 'unexpected identical class')
        if label == 'integrated':
            result = native(root, j, stock, candidate, exporter)
        else:
            result = measure(root,j,stock,src/program,root/label,candidate,root/'adapter/client',exporter)
        check(result['classes']=={k:ref[k] for k in ('sierra','compiled')} and result['files']==ref['files'], label)
        with (receipts/(label+'.json')).open('x') as f:
            json.dump(result,f,sort_keys=True,indent=2)
            f.write('\n')


if __name__=='__main__':
    run(*(Path(x).resolve() for x in sys.argv[1:]))
