"""Use an isolated test-only copy of the pinned decoder for field-by-field controls."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import random
import subprocess
import tempfile

from measure_codec import HERE, PIN, check, digest, project
from measure import parse

RADICES = [1, 1, 1, 1, 11, 10, 10, 12, 114, 2624, 194, 167, 194, 164, 32, 512, 143] + [135]*168
LIMIT = math.prod(RADICES)
HARNESS = """
#[cfg(test)]
mod codec_diff {
    use super::{baseline, decode, sibling, Position};
    use crate::blake_vectors::{SIGNATURE, SIGNATURE_ONE, SIGNATURE_FIVE, SIGNATURE_EIGHT};

    #[inline(never)]
    fn compare(input: Span<felt252>, accept: bool, routes: bool) {
        let old = baseline::decode(input);
        let new = decode(input);
        assert!(old.is_some() == accept);
        assert!(new.is_some() == accept);
        if !accept {
            return;
        }
        let a = old.unwrap();
        let b = new.unwrap();
        assert!(a.r == b.r);
        assert!(a.auth_top_rem == b.auth_top_rem);
        assert!(a.nonce == b.nonce);
        assert!(a.ctr == b.ctr);
        assert!(a.auth0_rem == b.auth0_rem);
        assert!(a.chains == b.chains);
        assert!(a.hi == b.hi);
        assert!(a.words == b.words);
        if routes {
            let mut route: u32 = 0;
            while route != 4 {
                let leaves = [
                    349_u32, if route >= 2 { 980 } else { 902 },
                    438, if route % 2 == 1 { 365 } else { 273 },
                ];
                let p = Position { leaves, packed: 0, u_log: 0 };
                let q = baseline::Position { leaves, packed: 0, u_log: 0 };
                let mut slot = 0;
                while slot != 36 {
                    let x: u256 = if slot % 2 == 0 {
                        0xffffffffffffffffffffffffffffffff
                    } else { 0 };
                    assert!(sibling(p, @b, slot, x) == baseline::sibling(q, @a, slot, x));
                    assert!(sibling(p, @b, slot, 0x55aa) == baseline::sibling(q, @a, slot, 0x55aa));
                    slot += 1;
                }
                route += 1;
            }
        }
    }

    #[test]
    #[available_gas(2000000000)]
    fn reference() {
        compare(SIGNATURE.span(), true, true);
        compare(SIGNATURE_ONE.span(), true, true);
        compare(SIGNATURE_FIVE.span(), true, true);
        compare(SIGNATURE_EIGHT.span(), true, true);
    }

    #[test]
    #[available_gas(2000000000)]
    fn reject_overflow_in_every_group() {
        compare(array![].span(), false, false);
        let mut pos: usize = 0;
        while pos != 89 {
            let mut groups = array![];
            let mut i = 0;
            while i != 89 {
                let x: felt252 = if i != pos { 0 }
                    else if i == 88 { 0x1000000000000000000000000000000000000000000000000000000000000 }
                    else { 0x100000000000000000000000000000000000000000000000000000000000000 };
                groups.append(x);
                i += 1;
            }
            compare(groups.span(), false, false);
            if pos == 0 {
                groups.append(0);
                compare(groups.span(), false, false);
            }
            pos += 1;
        }
    }
"""


def cases():
    rng = random.Random(20261215)
    for hi,lo in [(0, 0), (LIMIT-1, 2**20792-1), (LIMIT, 0), (LIMIT+1, 0),
                  (2**1272-1, 2**20792-1)]:
        yield hi, lo, True
    for i in (14, *range(23, 185, 9)):
        for delta in (-1, 0, 1):
            yield math.prod(RADICES[:i])+delta, rng.getrandbits(20792), False


def generate(original):
    old = original[:original.index("#[cfg(test)]")]
    old = old.replace("    words: Array<u128>,", "    pub words: Array<u128>,")
    old = old.replace("    hi: Array<u32>,", "    pub hi: Array<u32>,")
    src = ["\n#[cfg(test)]\nmod baseline {", old, "}", HARNESS]
    rows = list(cases())
    for i in range(0, len(rows), 8):
        src.append(f"#[test]\n#[available_gas(2000000000)]\nfn boundary_{i}() {{")
        for hi, lo, routes in rows[i:i+8]:
            data = ((hi << 20792) + lo).to_bytes(2758, "little")
            felt = [hex(int.from_bytes(data[j:j+31], "big")) for j in range(0,len(data),31)]
            src.append(f"compare(array![{', '.join(felt)}].span(), "
                       f"{str(hi<LIMIT).lower()}, {str(routes).lower()});")
        src.append("}")
    src.append("}")
    return "\n".join(src)


def run(jezero, drivers, work):
    source = work/"source"
    project(jezero, source, True)
    original = subprocess.check_output(["git", "-C", jezero, "show",
                                       PIN+":contracts/shrincs_golf/src/codec.cairo"], text=True)
    codec = source/"src/codec.cairo"
    with codec.open('a') as out:
        out.write(generate(original))
    data = dict(source=digest(codec), generated_inputs=len(list(cases())), wire_fields=89, tests={})
    for arm in ("main", "stock"):
        tree = drivers.parent.parent/("chaincompiler" if arm=="main" else "chainstock")
        args = [drivers/arm/"observe", "blake2s", source, "--starknet", "", work]
        result = subprocess.check_output(args, cwd=tree, text=True)
        data["tests"][arm] = parse(result, 22+math.ceil(len(list(cases()))/8))
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("jezero", "drivers", "dest"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = run(args.jezero.resolve(), args.drivers.resolve(), Path(tmp))
    with args.dest.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write("\n")
