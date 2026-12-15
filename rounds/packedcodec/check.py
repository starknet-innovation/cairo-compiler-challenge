"""Reconstruct every mask from the wire slots and run extra differential controls."""
from ast import literal_eval
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from compare import BASE, check, digest, invoke, native, parse, replay
from prepare import P, prepare
sys.path.insert(0, str(BASE/'codec'))
from review import schedule
from controls import PIN, cases, generate


def constants(text, name):
    return literal_eval(text.split('const '+name+':')[1].split('= ', 1)[1].split(';')[0])


def certify(original, source):
    slots = constants(original, 'PATH_SLOTS')
    rows = constants(source, 'PROJECTIONS')
    check(slots == constants(source, 'PATH_SLOTS') and len(slots) == len(rows) == 144, 'slots')
    for i, item in enumerate(slots):
        offset, matched = divmod(item, 32)
        group, shift = divmod(15960+offset, 248)
        lane = 2*group
        if shift >= 120:
            lane += 1
            shift -= 120
        width = 128 if lane % 2 else 120
        head = min(width-shift, 120-matched)
        tail = 120-matched-head
        check(0 <= tail <= 120 and 0 <= shift < width and 0 <= lane <= 161, 'bounds')
        a, h, t, scale, scale2, mask = rows[i]
        check((a, h, t, scale2, mask) == (lane, (2**head-1)<<shift, 2**tail-1,
                                         2**(matched+head), 2**matched-1), f'row {i}')
        check(0 < scale < P and (scale << shift) % P == 2**matched, f'factor {i}')
        check((2**head-1)*2**matched < 2**120, 'first term bound')
    schedule(source)


def extras():
    return '''
    #[test]
    #[available_gas(2000000000)]
    fn maximum_field_at_every_position() {
        let mut pos: usize = 0;
        while pos != 89 {
            let mut groups = array![];
            let mut i = 0;
            while i != 89 {
                let word: felt252 = if i == pos { -1 } else { 0 };
                groups.append(word);
                i += 1;
            }
            compare(groups.span(), false, false);
            pos += 1;
        }
    }

    #[test]
    #[available_gas(2000000000)]
    fn layer_offsets() {
        let mut route: u32 = 0;
        while route != 16 {
            let leaves = [
                if (route & 1) == 0 { 511_u32 } else { 512_u32 },
                if (route & 2) == 0 { 959_u32 } else { 960_u32 },
                if (route & 4) == 0 { 511_u32 } else { 512_u32 },
                if (route & 8) == 0 { 311_u32 } else { 312_u32 },
            ];
            let p = Position { leaves, packed: 0, u_log: 3 };
            let q = baseline::Position { leaves, packed: 0, u_log: 3 };
            let mut layer = 0;
            while layer != 5 {
                assert!(super::layer_slot(p, layer) == baseline::layer_slot(q, layer));
                layer += 1;
            }
            route += 1;
        }
    }
'''


def run(root, jezero):
    original = subprocess.check_output(['git', '-C', jezero, 'show',
                                        PIN+':contracts/shrincs_golf/src/codec.cairo'], text=True)
    diff = generate(original).rstrip()
    check(diff.endswith('}'), 'control module')
    diff = diff[:-1] + extras() + '}\n'
    n = len(list(cases()))
    results = dict(pin=PIN, generated=n, projections=144, arms={})
    for mode in ['ordinary', 'both']:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            src = dest/'src'
            prepare(root/'fusion/round'/mode, src)
            path = src/'src/codec.cairo'
            source = path.read_text()
            certify(original, source)
            path.write_text(source+diff)
            out = dest/'out'
            out.mkdir()
            simulated = mode == 'both'
            client = root/'adapter/client' if simulated else root.parent.parent/'chaincompiler'
            observer = root/('sim' if simulated else 'main')/'observe'
            raw = invoke(client, observer, 'blake2s', src, '--starknet', '', out)
            tests = parse(raw, 24+math.ceil(n/8))
            if simulated:
                replay(out)
            else:
                native(out, tests)
            results['arms'][mode] = dict(source=digest(path), tests=tests)
    return results


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()),
                     indent=2, sort_keys=True))
