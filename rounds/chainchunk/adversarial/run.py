"""Check hint bindings, model frame bytes and drive an unmodified Cairo VM."""
import argparse
from collections import Counter
from hashlib import blake2s, sha256
import json
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent
P = 2**251 + 17*2**192 + 1
MODS = (2**25, 135, 128)
AP, FP = 1024, 512


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check(value, msg):
    if not value:
        raise ValueError(msg)


def discover(casm):
    """Find all chunk sites by matching their three consecutive serialized hints."""
    code = [int(x, 16) for x in casm['bytecode']]
    hints = dict(casm['hints'])
    check(len(hints) == len(casm['hints']) and int(casm['prime'],16) == P, 'class format')
    def cell(offset):
        return dict(register='AP', offset=offset)
    def divisor(pc):
        hint = hints.get(pc, [{}])[0].get('DivMod', {})
        return int(hint.get('rhs', {}).get('Immediate', '0'), 16)
    def allocation(size):
        return [dict(AllocConstantSize=dict(size=dict(Immediate=hex(size)), dst=cell(0)))]
    positions = []
    for pc in sorted(hints):
        if tuple(divisor(pc+8*i) for i in range(3)) != MODS:
            continue
        check(code[pc-10] >> 48 == 0x10812, f'missing native BLAKE at {pc-10}')
        check(hints[pc-26] == allocation(16) and hints[pc-10] == allocation(8), 'frame allocation')
        for j, m in enumerate(MODS):
            at = pc+8*j
            hint = dict(lhs=dict(Deref=cell((-5, -5, -3)[j])), rhs=dict(Immediate=hex(m)),
                        quotient=cell(0), remainder=cell(1))
            check(hints[at] == [dict(DivMod=hint)], f'bad DivMod binding at {at}')
            check(code[at+3] == 2**128-m and code[at+6] == m, 'CASM modulus')
        positions.append(pc)
    groups = []
    for pc in positions:
        if not groups or pc != groups[-1][-1]+58:
            groups.append([])
        groups[-1].append(pc)
    check(sorted(map(len, groups)) == [1, 2, 4, 8], 'expected four chunk bodies')
    for group in groups:
        pc, last = group[0], group[-1]
        check(hints[last+27] == allocation(5), 'result allocation')
        local = {i for i in hints if pc-33 <= i < last+32}
        expected = {i+k for i in group for k in (-26,-10,0,8,16)} | {last+27}
        check(local == expected, 'unexpected hint')
        # AP-relative offsets at the first group are inferred from the emitted instructions.
        def addr(delta, ap_delta, operand=0):
            ins = code[pc+delta]
            reg = FP if ins & (1 << (48+operand)) else AP+ap_delta
            return reg + ((ins >> (16*operand)) & 65535) - 32768
        inputs = [addr(-26,4), addr(-27,3,1), addr(-24,5), addr(-23,5),
                  *(addr(k,5) for k in range(-22,-18)), addr(-29,2,1)]
        iv, rc = addr(-10,5,1), addr(0,14,1)
        check(len(set(inputs+[iv,rc])) == 11 and max(inputs+[iv,rc]) < AP, 'input cells')
        yield dict(start=pc-33, end=last+32, positions=group, iv=iv, rc=rc, inputs=inputs,
                   rc_offset=((code[pc] >> 32) & 65535)-32768)


def static_controls(casm, groups):
    """Exercise serialized binding and immediate checks independently of VM rejection."""
    hints = dict(casm['hints'])
    program = casm['bytecode']
    rejected = Counter()
    for group in groups:
        for frame in group['positions']:
            for pc in (frame, frame+8, frame+16):
                hint = hints[pc][0]['DivMod']
                for kind, container, key, forgery in [
                    ('lhs', hint['lhs']['Deref'], 'offset', -1),
                    ('rhs', hint['rhs'], 'Immediate', '0x1'),
                    ('quotient', hint['quotient'], 'offset', 1),
                    ('remainder', hint['remainder'], 'offset', 0),
                    ('shift', program, pc+3, '0x0'),
                    ('multiplier', program, pc+6, '0x1'),
                ]:
                    old, container[key] = container[key], forgery
                    try:
                        list(discover(casm))
                    except ValueError:
                        rejected[kind] += 1
                    else:
                        raise ValueError(f'accepted {kind} forgery at {pc}')
                    finally:
                        container[key] = old
    check(list(discover(casm)) == groups, 'static controls did not restore input')
    check(len(rejected)==6 and all(v==45 for v in rejected.values()), 'binding coverage')
    return rejected


def model(count, seed):
    vals = [0x43210000 ^ seed, 65535, 0x12345678, 0xfedcba98,
            0xffffffff, 0, seed, 0xfedcba98, 65535]
    header, cursor, lo, hi, a, b, c, d, high = vals
    rows = []
    for i in range(count):
        msg = [header, cursor+2*i+high*256, lo, hi, a, b, c, d]+[0]*8
        words = struct.unpack('<8I', blake2s(struct.pack('<16I', *msg)).digest())
        a, b, c, raw, e, f = words[:6]
        wide = e+f*2**32
        residue = wide % 135
        high, coefficient = divmod(residue, 128)
        d = raw % 2**25 + coefficient*2**25
        rows.append(dict(msg=msg, words=words, x=[raw, wide, residue]))
    return dict(vals=vals, rows=rows, output=[a,b,c,d,high])


def tests(group):
    count = len(group['positions'])
    corpus = []
    for i, pc in enumerate(group['positions']):
        # One positive-quotient example per location permits a shifted-remainder
        # forgery preserving the integer equality, even for the final radix.
        for seed in range(1, 100000):
            witness = model(count, seed)
            xs = witness['rows'][i]['x']
            if all(x >= m and x % m < m-1 for x,m in zip(xs, MODS)):
                break
        else:
            raise ValueError('no seed')
        bad = []
        for j, (x,m) in enumerate(zip(xs, MODS)):
            q,r = divmod(x,m)
            alias = (q-pow(m,-1,P)) % P
            check(alias >= 2**128 and (alias*m+r+1) % P == x, 'field alias')
            mutations = [
                ('wrong_quotient', q+1, r, 7),
                ('wrong_remainder', q, r+1, 7),
                ('shifted_remainder', q-1, r+m, 4),
                ('negative_remainder', q+1, P+r-m, 1),
                ('field_alias', alias, r+1, 0),
                ('quotient_at_bound', 2**128, r, 0),
            ]
            for name,u,v,off in mutations:
                check(((u*m+v) % P == x) == (name in ('shifted_remainder',
                      'negative_remainder', 'field_alias')), 'mutation precondition')
                bad.append(dict(name=name, pc=pc+8*j, q=hex(u), r=hex(v), offset=off))
        corpus.append(dict(**witness, bad=bad))
    return corpus


def run(tree, casm_file, scratch, libs):
    scratch.mkdir(exist_ok=True, parents=True)
    casm = json.loads(casm_file.read_text())
    groups = list(discover(casm))
    rejected = static_controls(casm, groups)
    plan = scratch/'fixtures.json'
    plan.write_text(json.dumps([dict(**g, cases=tests(g)) for g in groups]))
    deps = tree/'target/release/deps'
    vm, = deps.glob('libcairo_vm-*.rlib')
    serde_hash = json.loads(libs.read_text())['serde_json']
    serde, = [p for p in deps.glob('libserde_json-*.rlib') if digest(p) == serde_hash]
    exe = scratch/'vm_cases'
    subprocess.run(['rustc', '--edition=2024', '-Dwarnings', '-C', 'overflow-checks=yes',
                    '-L', f'dependency={deps}', '--extern', f'cairo_vm={vm}',
                    '--extern', f'serde_json={serde}', HERE/'vm_cases.rs', '-o', exe],
                   check=True, cwd=tree)
    raw = subprocess.check_output([exe, casm_file, plan], text=True, cwd=scratch)
    observations = [json.loads(line) for line in raw.splitlines()]
    check(len(observations) == 15*19, 'observations')
    counts = Counter(o['kind'] for o in observations)
    check(counts['honest'] == 15 and len(counts) == 7 and
          all(v == 45 for k,v in counts.items() if k != 'honest'), 'coverage')
    sites = {pc+step for g in groups for pc in g['positions'] for step in (0,8,16)}
    for kind in counts.keys()-{'honest'}:
        check({o['hint_pc'] for o in observations if o['kind']==kind} == sites, kind)
    return dict(casm=digest(casm_file), vm=digest(vm), fixtures=digest(plan),
                checker_rejections=rejected, serde_json=serde_hash,
                sources={n:digest(HERE/n) for n in ('run.py','vm_cases.rs')},
                groups=groups, counts=counts, observations=observations)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('tree','casm','scratch','libs'):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.tree.resolve(), args.casm.resolve(), args.scratch.resolve(), args.libs.resolve()),
                     indent=2, sort_keys=True))
