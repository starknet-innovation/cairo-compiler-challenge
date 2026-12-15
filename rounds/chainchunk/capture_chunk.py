"""Capture ordinary native SHRiNCS chunks against frozen stock on a single host."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FRAMES = HERE.parent/'framefusion'
B = HERE.parent/'blakechain'
PACK = HERE.parent/'packedcodec'
sys.path.insert(0, str(FRAMES))
from capture import manifest, read
from boundaries import cases
from audit import ENV, NAMES, PINS, check, digest, host, parse
from bundle import encoded, vectors

FILES = ['tests.log', *(name + ext for name in NAMES for ext in ('.bin', '.json'))]
ID = 'blake2s_chain_chunk'


def run(tree, *args):
    return subprocess.check_output(args, cwd=tree, env=ENV, text=True)


def validate(out):
    tests = parse((out/'tests.log').read_text(), 20)
    refs = gzip.decompress((B/'assurance/oracle.bin.gz').read_bytes())
    check(len(refs) == 4*2262*64, 'oracle')
    traces = {}
    for i, name in enumerate(NAMES):
        row, = [v for k,v in tests.items() if k.endswith('::'+name)]
        log = read(out/(name+'.json'))
        raw = (out/(name+'.bin')).read_bytes()
        check(log['counts'] == [row['steps']-2262,0,2262,0], 'opcode counts')
        check(sum(log['pcs'].values()) == 2262 and sum(log['functions'].values()) == row['steps'], name)
        check(len(raw) == 2262*96, 'trace size')
        for j in range(2262):
            pos = (i*2262+j)*64
            block = refs[pos:pos+64]
            check(raw[96*j:96*j+96] == block+hashlib.blake2s(block).digest(), (name, j))
        traces[name] = dict(counters=row, outside=row['steps']-2262,
                            native_finalize=2262, trace=digest(out/(name+'.bin')))
    return dict(tests=tests, traces=traces)


def export(tree, tool, app, j, out, stock):
    meta = run(tree, tool/'export', 'blake2s', app, out/'sierra.json', out/'casm.json')
    (out/'class.json').write_text(meta)
    info = json.loads(meta)
    check(info['abi'] == stock['abi'] and info['entries'] == stock['entries'], 'contract ABI')
    check(info['unsupported'].startswith('Libfunc '+ID+' is not allowed'), 'default admission')
    allowed = read(tree/'crates/cairo-lang-starknet-classes/src/allowed_libfuncs_lists/audited.json')
    check(ID not in allowed['allowed_libfuncs'], 'already allowed')
    allowed['allowed_libfuncs'][ID] = None
    (out/'allow.json').write_bytes(encoded(allowed))
    run(tree, tree/'target/release/starknet-sierra-compile', '--allowed-libfuncs-list-file',
        out/'allow.json', out/'sierra.json', out/'recompiled.json')
    check(read(out/'recompiled.json') == read(out/'casm.json'), 'CLI recompile')
    return dict(classes=json.loads(run(tree, 'node', B/'hash.cjs', j, out)),
                files={k:digest(out/k) for k in ['sierra.json','casm.json']},
                inputs=manifest(app), sierra=info['sierra'], casm=info['bytecode'],
                unsupported=info['unsupported'])


def probe(tree, tool, app, out):
    items = cases()
    with TemporaryDirectory() as tmp:
        src = Path(tmp)/'app'
        shutil.copytree(app,src)
        with (src/'src/hash/blake2s.cairo').open('a') as f:
            f.write('\n'+'\n'.join(items))
        log = run(tree, tool/'observe', 'blake2s', src, '--starknet', '', tmp)
        parsed = parse(log,20+len(items))
        check(all('sdk_shrincs_golf::hash::blake2s::boundary_'+str(i) in parsed
                  for i in range(len(items))), 'boundary suite')
        (out/'boundaries.log').write_text(log)
        return dict(passed=len(parsed), log=digest(out/'boundaries.log'))


def capture(root, j, tree, tool, dest):
    dest.mkdir()
    stock_tree = root.parent.parent/'chainstock'
    stock = read(B/'audit.json')['results']['stock']
    check(run(stock_tree,'git','rev-parse','HEAD').strip() == PINS['stock'], 'stock pin')
    check(not run(tree,'git','status','--porcelain'), 'dirty compiler')
    check(run(tree,'git','rev-parse','HEAD^').strip().startswith('5dc08c62a'), 'parent pin')
    check(run(j,'git','rev-parse','HEAD').strip().startswith('43eb5c4cd'), 'Jezero')
    control = root/'fusion/round/ordinary'
    check(manifest(control) == read(FRAMES/'ordinary.json')['inputs'], 'ordinary')
    run(HERE, sys.executable, '-B', HERE/'prepare.py', control, dest/'chunk')
    run(HERE, sys.executable, '-B', PACK/'prepare.py', dest/'chunk', dest/'packed')
    receipt = dict(compiler=run(tree,'git','rev-parse','HEAD').strip(), machine=host(),
                   tools={f:digest(tool/f) for f in ('observe','export')},
                   generator=digest(HERE/'prepare.py'), packed_generator=digest(PACK/'prepare.py'),
                   stock=PINS['stock'], inputs=manifest(root/'source'), samples=[], results={})
    raw = {}
    for name in ('stock','chunk','packed'):
        out = dest/(name+'-out')
        out.mkdir()
        if name != 'stock':
            receipt[name] = export(tree,tool,dest/name,j,out,stock)
    for arm in 'AABBAABBAACCAACCA':
        name = dict(A='stock',B='chunk',C='packed')[arm]
        out = dest/(name+'-out')
        cwd, driver, src = (stock_tree,root/'stock',root/'source') if arm=='A' else (tree,tool,dest/name)
        log = run(cwd,driver/'observe','blake2s',src,'--starknet','',out)
        (out/'tests.log').write_text(log)
        result = validate(out)
        check(result['tests'].keys() == stock['tests'].keys(), 'cases')
        if arm == 'A':
            check(result['tests'] == stock['tests'], 'stock drift')
        check(receipt['results'].setdefault(name,result) == result, 'counter drift')
        data = {f:base64.b64encode((out/f).read_bytes()).decode() for f in FILES}
        check(raw.setdefault(name,data) == data, 'observation drift')
        receipt['samples'].append([arm, digest(out/'tests.log')])
        print(name, result['traces'][NAMES[0]]['counters'],flush=True)
    for name in ('chunk','packed'):
        out = dest/(name+'-out')
        receipt[name]['boundaries'] = probe(tree,tool,dest/name,out)
        raw[name]['boundaries.log'] = base64.b64encode((out/'boundaries.log').read_bytes()).decode()
    (dest/'observations.json.gz').write_bytes(gzip.compress(encoded(raw),mtime=0))
    (dest/'results.json').write_bytes(encoded(receipt))


if __name__ == '__main__':
    capture(*(Path(p).resolve() for p in sys.argv[1:]))
