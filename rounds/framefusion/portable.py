"""Specialize the two internal chain shapes to ordinary BLAKE finalization."""
from pathlib import Path
import shutil
import sys


def prepare(src, dest):
    shutil.copytree(src, dest)
    p=dest/'src/hash/blake2s.cairo'
    s=p.read_text()
    a=s.index('// Experimental target boundary.')
    b=s.index('pub(crate) fn pair_words',a)
    s=s[:a]+s[b:]
    a=s.index('    let descriptor = BoxTrait::new([',s.index('pub(crate) fn guard('))
    b=s.index('\n}',a)
    s=s[:a]+'''    let frame = ChainFrame {
        header_low: header(addr, 3, index, depth), header_high: 0,
        address_low: addr.lo, address_high: addr.hi, iv: initial_state(),
    };
    let mut step: felt252 = start.into();
    let limit: felt252 = end.into();
    let mut state = node;
    if addr.prefix == 57344 && depth == 2 && start == 0 && end != 0 {
        state = extend_one(frame, 0, state, true);
        step = 1;
    }
    while step != limit {
        state = extend_one(frame, step, state, false);
        step += 1;
    }
    state'''+s[b:]
    a=s.index('    let descriptor = BoxTrait::new([',s.index('pub(crate) fn column('))
    b=s.index('\n}',a)
    s=s[:a]+'''    let frame = ChainFrame {
        header_low: header(addr, 0, leaf, lo), header_high: hi,
        address_low: addr.lo, address_high: addr.hi, iv: initial_state(),
    };
    let mut step: felt252 = start.into();
    let limit: felt252 = end.into();
    let mut state = node;
    let pairs = ends.len();
    if pairs == 0 {
        while step != limit {
            state = extend_one(frame, step, state, false);
            step += 1;
        }
    } else if start != end {
        let ordinary = if end == 53 { 18 } else { 19 };
        let mut index = (3 * (chain - ordinary) + (end - start) - 1) % pairs;
        while step != limit {
            let [la, lb, lc, ld, lh, ra, rb, rc, rd, rh] = *ends.at(index);
            let left = ChainState { a: la, b: lb, c: lc, d: ld, high: lh };
            let right = ChainState { a: ra, b: rb, c: rc, d: rd, high: rh };
            state = extend_three(frame, step, state, left, right);
            index = if index == 0 { pairs - 1 } else { index - 1 };
            step += 1;
        }
    }
    state'''+s[b:]
    p.write_text(s)


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
