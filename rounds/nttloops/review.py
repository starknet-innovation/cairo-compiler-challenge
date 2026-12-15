"""Offline VM witness comparison and Lean instruction-window review."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROLES = ('stock', 'integrated', 'ntt')
Q = 12289
RC = 2**128
P = 2**251 + 17*2**192 + 1
BOUND = 'bounded_int_div_rem<u128, BoundedInt<12289, 12289>>'
FAST = f'bounded_int_div_rem<BoundedInt<0, {RC-1}>, BoundedInt<12289, 12289>>'
TESTS = {f'probe::full_{h}_{t}' for h in ('shake','blake') for t in ('hint','direct')}


def accepts(x, q, r):
    return (0 <= x < RC and 0 <= q < RC and 0 <= r < RC
            and (r + RC - Q) % P < RC and (q * Q + r) % P == x)


def verify(role, data):
    if set(data['tests']) != TESTS:
        raise ValueError('missing test')
    snapshots = {}
    counts = {}
    for name in sorted(TESTS):
        test = data['tests'][name]
        visits = Counter()
        witness = []
        for pc, raw_x, raw_q, raw_r in test['witnesses']:
            site = data['sites'][str(pc)]
            x, q, r = map(int, (raw_x, raw_q, raw_r))
            if (q, r) != divmod(x, Q) or not accepts(x,q,r):
                raise ValueError('bad quotient or remainder')
            for q1,r1 in [(q+1,r),(q,r+1),(q-1,r+Q),(q+RC,r),(q,r+P)]:
                if accepts(x,q1,r1):
                    raise ValueError('mutated witness accepted')
            fn = site['func']
            if '::falcon512_fast::ntt_falcon512_fast_u16_unchecked' in fn:
                phase = 'forward'
                expected = FAST
            elif '::engine::reduce_pass::' in fn or '::engine::intt::' in fn:
                phase = 'intermediate' if '::reduce_pass::' in fn else 'final'
                expected = BOUND if role == 'ntt' else 'u128_safe_divmod'
            else:
                raise ValueError(fn)
            if site['sierra'] != expected:
                raise ValueError((name, role, fn, expected, site['sierra']))
            if phase != 'forward' and role=='ntt' and 'NonZero(12289)' not in fn:
                raise ValueError('unbound loop')
            visits[phase]+=1
            witness.append((phase,x,q,r))
        required = (dict(forward=1024) if name.endswith('hint')
                    else dict(forward=512,intermediate=512,final=512))
        if visits != required:
            raise ValueError((name, visits))
        counts[name] = dict(steps=test['steps'], **visits)
        snapshots[name]=witness
    return snapshots,counts


def certify(data):
    sites = [(int(pc),s) for pc,s in data['sites'].items()
             if '::engine::' in s['func'] and s['sierra']==BOUND]
    expected=[(8,3+4*i) for i in range(8)]+[(8,2),(10,3)]
    guards=[]
    if len(sites)!=len(expected):
        raise ValueError('missing inverse windows')
    for (pc,s),(fp,offset) in zip(sorted(sites),expected):
        code=s['instructions']
        guards.append(f'#guard Loop.template {fp} {offset} == {json.dumps(code)}')
        for i,row in enumerate(code):
            changed=code.copy()
            changed[i]=row.replace('12289','12290') if '12289' in row else row.replace('[ap + ', '[fp + ')
            if changed==code:
                raise ValueError('ineffective mutation')
            guards.append(f'#guard Loop.template {fp} {offset} != {json.dumps(changed)}')
    with tempfile.TemporaryDirectory() as out:
        p=Path(out)/'Main.lean'
        p.write_text((HERE/'Loop.lean').read_text()+'\n'+'\n'.join(guards)+'\n')
        result=subprocess.check_output(['lean','-DwarningAsError=true',p],text=True)
        if 'sorryAx' in result or result.count('depends on axioms')!=3:
            raise ValueError(result)
    return [p for p,_ in sorted(sites)]


if __name__=='__main__':
    pins = json.loads((HERE/'receipt.json').read_text())
    baseline=None
    for role in ROLES:
        raw=gzip.decompress((HERE/(role+'.json.gz')).read_bytes())
        if sha256(raw).hexdigest()!=pins[role]['trace_sha256']:
            raise ValueError('changed capture')
        data=json.loads(raw)
        witness,counts=verify(role,data)
        if counts!=pins[role]['tests']:
            raise ValueError('changed costs or coverage')
        if baseline is None:
            baseline=witness
        if witness!=baseline:
            raise ValueError('ordered transcript differs')
        print(role, {k:v['steps'] for k,v in counts.items()})
    if certify(data)!=pins['inverse_pcs']:
        raise ValueError('unexpected CASM locations')
    print('5120 matching ordered reductions per compiler, 10 checked CASM windows')
