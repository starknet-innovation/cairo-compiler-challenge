"""Replace only runs of ordinary single-node steps in the portable account."""
from pathlib import Path
import shutil
import sys


HELPERS = """
// Regular, unkeyed zero-tail frames. The caller handles the exceptional
// first guard and every pair-absorbing step separately.
#[allow(extern_outside_corelib)]
extern fn blake2s_chain_chunk<const N: usize>(
    iv: Box<[u32; 8]>, header: u32, cursor: u16, lo: u32, hi: u32,
    a: u32, b: u32, c: u32, d: u32, high: u16,
) -> Box<[u32; 5]> implicits(core::RangeCheck) nopanic;

#[inline(always)]
fn chunk<const N: usize>(frame: ChainFrame, step: u32, state: ChainState) -> ChainState {
    let cursor = frame.header_high + 2 * step;
    let [a, b, c, d, high] = blake2s_chain_chunk::<N>(
        frame.iv, frame.header_low, cursor.try_into().unwrap(), frame.address_low,
        frame.address_high, state.a, state.b, state.c, state.d, state.high.try_into().unwrap(),
    ).unbox();
    ChainState { a, b, c, d, high }
}

#[inline(never)]
fn regular(frame: ChainFrame, mut step: u32, limit: u32, mut node: ChainState) -> ChainState {
    while limit - step >= 8 {
        node = chunk::<8>(frame, step, node);
        step += 8;
    }
    if limit - step >= 4 {
        node = chunk::<4>(frame, step, node);
        step += 4;
    }
    if limit - step >= 2 {
        node = chunk::<2>(frame, step, node);
        step += 2;
    }
    if step == limit { node } else { chunk::<1>(frame, step, node) }
}

"""


def prepare(src, dest):
    shutil.copytree(src, dest)
    path = dest / 'src/hash/blake2s.cairo'
    s = path.read_text()
    a = s.index('#[inline(always)]\npub(crate) fn guard(')
    b = s.index('    let mut step:', a)
    c = s.index('    let mut state = node;', b)
    d = s.index('    while step != limit', c)
    e = s.index('\n}', d)
    s = (s[:a] + HELPERS + s[a:b] + '    let mut step = start;\n' + s[c:d] +
         '    regular(frame, step, end, state)' + s[e:])
    a = s.index('    if pairs == 0 {', s.index('pub(crate) fn column('))
    b = s.index('    } else if start != end', a)
    s = s[:a] + '    if pairs == 0 {\n        state = regular(frame, start, end, node);\n' + s[b:]
    path.write_text(s)


if __name__ == '__main__':
    prepare(*map(Path, sys.argv[1:]))
