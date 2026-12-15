"""Specialize exactly two-node span calls without changing the generic hash."""
from pathlib import Path
import shutil
import sys

def prepare(src,dest):
    shutil.copytree(src,dest)
    base=dest/'src'
    h=base/'hash.cairo'
    h.write_text(h.read_text()+'''
// The fixed two-node call sites encode a zero third node.
#[inline(always)]
pub(crate) fn pair_frame(
    kind: u8, layer: u32, address: u64, index: u32, depth: u32, step: u32, pair: [u256; 2],
) -> u256 {
    let [a, b] = pair;
    let kind: felt252 = (kind & 15).into();
    let layer: felt252 = (layer & 15).into();
    let index: felt252 = (index & 4095).into();
    let depth: felt252 = (depth & 31).into();
    let step: felt252 = (step & 127).into();
    let mask = Into::<u64, felt252>::into(hi_bit(a)) + 2 * Into::<u64, felt252>::into(hi_bit(b));
    let header = kind * 0x100 + layer * 0x1000 + index * 0x10000 + depth * 0x10000000
        + step * 0x200000000 + mask * 0x10000000000;
    let (a0, a1) = words(a.low);
    let (b0, b1) = words(b.low);
    digest_frame([header.try_into().unwrap(), address, a0, a1, b0, b1, 0, 0])
}
''')
    ft=base/'fts.cairo'
    a,tests=ft.read_text().split('#[cfg(test)]',1)
    a=a.replace('chain_value, circuit,','chain_value, pair_frame,').replace('circuit(', 'pair_frame(')
    assert a.count('pair_frame(')==4
    for arg in ('pair','next'):
        a=a.replace(arg+'.span())',arg+')')
    ft.write_text(a+'#[cfg(test)]'+tests)
    ht=base/'hypertree.cairo'
    s=ht.read_text().replace('circuit(2, layer.number, layer.tree, index, height, nonce, array![left, right].span())',
        'crate::hash::pair_frame(2, layer.number, layer.tree, index, height, nonce, [left, right])')
    assert 'crate::hash::pair_frame' in s
    ht.write_text(s)
    b=base/'hash/blake2s.cairo'
    s=b.read_text().replace('use super::{WORD_BASE, words};','use super::words;').replace('pub(crate) fn digest_frame','#[inline(always)]\npub(crate) fn digest_frame')
    i=s.index('    let b: u128 = b.into();')
    j=s.index('\n}',i)
    s=s[:i]+'''    let x: felt252 = Into::<u32, felt252>::into(a)
        + 0x100000000 * (Into::<u32, felt252>::into(b)
            + 0x100000000 * (Into::<u32, felt252>::into(c) + 0x100000000 * Into::<u32, felt252>::into(d)));
    x.try_into().unwrap()'''+s[j:]
    b.write_text(s)
if __name__=='__main__': prepare(*map(Path,sys.argv[1:]))
