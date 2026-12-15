"""Re-run the pinned observers in ABBA order against both framefusion arms."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from prepare import prepare

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'blakechain'
sys.path.insert(0, str(BASE))
from measure_chain import ENV, NAMES, check, digest, host, parse, replay


def invoke(cwd, *args):
    return subprocess.check_output(args, text=True, env=ENV, cwd=cwd)


def native(out, tests):
    refs = gzip.decompress((BASE/'assurance/oracle.bin.gz').read_bytes())
    traces = {}
    for i, name in enumerate(NAMES):
        case, = [k for k in tests if k.endswith('::'+name)]
        data = json.loads((out/(name+'.json')).read_text())
        raw = (out/(name+'.bin')).read_bytes()
        check(len(raw) == 2262*96, name)
        for j in range(2262):
            offset = (i*2262+j)*64
            block = refs[offset:offset+64]
            check(raw[j*96:j*96+96] == block+hashlib.blake2s(block).digest(), (name, j))
        steps = tests[case]['steps']
        check(data['counts'] == [steps-2262, 0, 2262, 0], 'native opcode')
        check(sum(data['functions'].values()) == steps, 'trace length')
        traces[name] = dict(trace=digest(out/(name+'.bin')), functions=data['functions'])
    return traces


def run(root, jezero, work, mode, stock):
    current = root/'fusion/round'/mode
    baseline = HERE.parent/'framefusion'/(mode+'.json')
    prior = json.loads(baseline.read_text())
    simulated = mode == 'both'
    workspace = root.parent.parent
    client = root/'adapter/client' if simulated else workspace/'chaincompiler'
    compiler = workspace/('chaincasm' if simulated else 'chaincompiler')
    observer = root/('sim' if simulated else 'main')/'observe'
    exporter = root/('extension' if simulated else 'main')/'export'
    out = work/'classes'
    out.mkdir(parents=True)
    src = work/'new'
    prepare(current, src)
    inputs = {str(p.relative_to(src)): digest(p) for p in sorted(src.rglob('*')) if p.is_file()}
    check({k for k in inputs.keys() | prior['inputs'].keys()
           if inputs.get(k) != prior['inputs'].get(k)} == {'src/codec.cairo'}, 'source scope')
    check(all(digest(current/k) == v for k, v in prior['inputs'].items()), 'paired source drift')
    cls = invoke(compiler, exporter, 'blake2s', src, out/'sierra.json', out/'casm.json')
    (out/'class.json').write_text(cls)
    meta = json.loads(cls)
    check(meta['abi'] == stock['abi'], 'ABI')
    selectors = lambda row: {k: [x['selector'] for x in v] for k,v in row['entries'].items()}
    check(selectors(meta) == selectors(stock), 'selectors')
    check(('blake2s_chain' in meta['unsupported']) if simulated else meta['unsupported'] is None,
          'compatibility')
    classes = json.loads(invoke(compiler, 'node', BASE/'hash.cjs', jezero, out))
    sizes = {f: len(json.loads((out/f).read_text())[k])
             for f, k in [('casm.json', 'bytecode'), ('sierra.json', 'sierra_program')]}
    samples = []
    metrics = {}
    for arm in 'ABBA':
        dest = work/arm
        dest.mkdir(exist_ok=True)
        log = invoke(client, observer, 'blake2s', current if arm == 'A' else src, '--starknet', '', dest)
        (dest/'tests.log').write_text(log)
        tests = parse(log, 20)
        check(tests.keys() == stock['tests'].keys(), 'tests')
        traces = replay(dest) if simulated else native(dest, tests)
        if arm == 'A':
            check(tests == prior['results']['sim' if simulated else 'tests'], 'control')
        if simulated:
            for name, r in traces.items():
                case, = [k for k in tests if k.endswith('::'+name)]
                check(tests[case]['steps'] == r['outside']+r['dispatches']+92, name)
        sample = dict(tests=tests, traces=traces)
        check(metrics.setdefault(arm, sample) == sample, 'instability')
        samples.append([arm, digest(dest/'tests.log')])
        print(mode, arm, next(v for k,v in tests.items() if k.endswith(NAMES[0])), flush=True)
    return dict(inputs=inputs, baseline=digest(baseline), classes=classes, sizes=sizes,
                files={k: digest(out/k) for k in sizes}, abi=meta['abi'], entries=meta['entries'],
                unsupported=meta['unsupported'], observer=digest(observer), exporter=digest(exporter),
                samples=samples, results=metrics['B'])


if __name__ == '__main__':
    root, jezero, work, target = map(lambda p: Path(p).resolve(), sys.argv[1:])
    stock = json.loads((BASE/'audit.json').read_text())['results']['stock']
    result = {mode: run(root, jezero, work/mode, mode, stock) for mode in ['ordinary', 'both']}
    result.update(machine=host(), generator=digest(HERE/'prepare.py'))
    with target.open('x') as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write('\n')
