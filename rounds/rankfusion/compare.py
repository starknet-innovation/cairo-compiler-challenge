"""Use the pinned stock observer and chain simulator, with independent four-frame replay."""
from pathlib import Path
import json
import subprocess
import sys

from prepare import prepare

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'blakechain'
sys.path.insert(0, str(BASE))
from measure_chain import ENV, NAMES, check, digest, measure, parse, replay


def run(root, jezero, tmp):
    paired = json.loads((BASE / 'frames/paired.json').read_text())
    src = tmp / 'candidate'
    prepare(root / 'paired', src)
    workspace = root.parent.parent
    client = root / 'adapter/client'
    exporter = root / 'extension/export'
    result = measure(root, jezero, workspace / 'chainstock', src, tmp / 'comparison',
                     workspace / 'chaincasm', client, exporter)
    check(result['binaries'] == paired['binaries'], 'different observer')
    check(result['exporter'] == paired['exporter'], 'different exporter')
    check(result['results']['stock'] == paired['results']['stock'], 'stock')
    changed = {f for f in paired['inputs'].keys() | result['inputs'].keys()
               if paired['inputs'].get(f) != result['inputs'].get(f)}
    check(changed == {'src/wots.cairo', 'src/wots/wots_table.cairo'}, 'scope')
    samples = []
    for label in ['paired', 'candidate', 'candidate', 'paired']:
        source, prior = (root / 'paired', paired) if label == 'paired' else (src, result)
        dest = tmp / label / 'observer' if label == 'paired' else tmp / 'refreshed'
        dest.mkdir(parents=True, exist_ok=True)
        log = subprocess.check_output([root / 'sim/observe', 'blake2s', source, '--starknet',
                                       '', dest], cwd=client, env=ENV, text=True)
        tests = parse(log, 20)
        check(tests == prior['results']['sim'], label + ' counters')
        check(replay(dest) == prior['results']['traces'], label + ' trace')
        samples.append([label, next(v for k, v in tests.items() if k.endswith(NAMES[0]))])
    result['paired_control'] = {'receipt': digest(BASE / 'frames/paired.json'), 'samples': samples}
    result['generator'] = digest(HERE / 'prepare.py')
    result['words'] = {}
    for label, folder in [('paired', root / 'pairdata/classes'),
                          ('candidate', tmp / 'comparison/classes')]:
        prior = paired if label == 'paired' else result
        sizes = {}
        for name, key in [('sierra.json', 'sierra_program'), ('casm.json', 'bytecode')]:
            check(digest(folder / name) == prior['files'][name], name)
            sizes[name] = len(json.loads((folder / name).read_text())[key])
        result['words'][label] = sizes
    return result


if __name__ == '__main__':
    root, jezero, tmp, output = (Path(p).resolve() for p in sys.argv[1:])
    results = run(root, jezero, tmp)
    with output.open('x') as f:
        json.dump(results, f, sort_keys=True, indent=2)
        f.write('\n')
