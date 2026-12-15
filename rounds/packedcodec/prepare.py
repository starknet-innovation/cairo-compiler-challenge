"""Generate the checked codec in an isolated framefusion source tree."""
from ast import literal_eval
from pathlib import Path
import shutil
import sys

P = 2**251 + 17*2**192 + 1
ROW = '(u32, u128, u128, felt252, felt252, u128)'


def project(source):
    i = source.index('// (lane, divisor,')
    j = source.index('];', i)
    rows = literal_eval(source[source.index('= [', i)+2:j+1])
    assert len(rows) == 144
    out = [
        '// Shift the mask into the first lane. The first scale includes the reciprocal',
        '// of the old divisor. Every masked value is exactly divisible by that divisor.',
        '// (lane, first_mask, second_mask, first_scale, second_scale, matched_mask)',
        f'const PROJECTIONS: [{ROW}; 144] = [',
    ]
    for lane, divisor, head, tail, first, second, matched in rows:
        assert divisor > 0 and divisor & (divisor - 1) == 0
        assert head*divisor < 2**128
        factor = first * pow(divisor, -1, P) % P
        assert factor*divisor % P == first
        out.append(f'    ({lane}, {head*divisor:#x}, {tail:#x}, {factor:#x}, {second:#x}, {matched:#x}),')
    source = source[:i]+'\n'.join(out)+'\n'+source[j:]
    source = source.replace('    offset: u32,', f'    table: Span<{ROW}>,')
    source = source.replace('    PathRow { offset: shape(position) * N_MERKLE }', '''    let slots = PROJECTIONS;
    let start = shape(position) * N_MERKLE;
    PathRow { table: slots.span().slice(start, 144 - start) }''')
    i = source.index('pub(crate) fn from_row(')
    j = source.index('    let high: felt252', i)
    return source[:i]+'''#[inline(always)]
pub(crate) fn from_row(row: PathRow, sig: @ParsedSig, slot: u32, node: u256) -> u256 {
    let (lane, head, tail, first_scale, second_scale, matched) = *row.table.at(slot);
    let mut pair = sig.words.span().slice(lane, 2);
    let [first, second] = (*pair.multi_pop_front::<2>().unwrap()).unbox();
'''+source[j:]


def prepare(source, dest):
    if not __debug__:
        raise ValueError('assertions must be enabled')
    shutil.copytree(source, dest)
    path = dest/'src/codec.cairo'
    s = project(path.read_text())

    # Each of four batches checks 22 complete groups. The final short group
    # has already been removed and keeps its original stricter padding check.
    i = s.index('        let [g0')
    j = s.index('    }\n    let high:', i)
    names = ', '.join(f'g{k}' for k in range(22))
    s = (s[:i]+f'        let [{names}] = (*signature.multi_pop_front::<22>()?).unbox();\n'
         + ''.join(f'        append_group(ref words, g{k})?;\n' for k in range(22))+s[j:])
    s = s.replace('#[inline(never)]\nfn nine', '#[inline(always)]\nfn nine')

    # Keep one cursor for the 16 metadata digits, 133 chains and 36 high parts.
    i = s.index('    let top: u128')
    head = ', '.join(f'x{k}' for k in range(16))
    s = s[:i]+f'''    let mut head = digits;
    let [{head}] = (*head.multi_pop_front::<16>().unwrap()).unbox();
'''+s[i:]
    for k in range(16):
        s = s.replace(f'*digits.at({k})', f'x{k}')
    s = s.replace('let mut chain_digits = digits.slice(16, 133);',
                  'let mut chain_digits = head;')
    s = s.replace('let mut last = digits.slice(149, 36);', 'let mut last = chain_digits;')

    # Unroll the four-element prefix and retain checked bounds for layer > 4.
    i = s.index('    let leaves =', s.index('pub fn layer_slot'))
    j = s.index('\n}', i)
    s = s[:i]+'''    let leaves = position.leaves;
    let [l0, l1, l2, _] = leaves;
    let mut slot = position.u_log;
    if layer == 0 { return slot; }
    slot += path_len(0, l0) - 1;
    if layer == 1 { return slot; }
    slot += path_len(1, l1) - 1;
    if layer == 2 { return slot; }
    slot += path_len(2, l2) - 1;
    if layer == 3 { return slot; }
    slot + (path_len(3, *leaves.span().at(layer - 1)) - 1)'''+s[j:]
    path.write_text(s)


if __name__ == '__main__':
    prepare(*map(Path, sys.argv[1:]))
