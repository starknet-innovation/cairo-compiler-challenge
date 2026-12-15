"""Cross-check complete SHAKE-256 verification on two independent transaction signatures.

A slow direct inverse DFT independently checks the signer vectors and makes all
512 coefficient values available to the Cairo consistency test.
"""
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
import sys

from capture import ENV, identity
from oracle import N, Q, evaluate, norm, point, roots, unpack
from workload import PIN, JEZERO, ROOT, run, project


def inverse(y):
    # For roots r of x^512+1, sum_j r_j^(k-i) is zero unless i=k.
    if len(y) != N:
        raise ValueError("frequency count")
    inv_n = pow(N, -1, Q)
    out = [0]*N
    for value, x in zip(y, roots()):
        inverse_x = pow(x, -1, Q)
        term = value * inv_n % Q
        for i in range(N):
            out[i] += term
            term = term * inverse_x % Q
    return [n % Q for n in out]


def validate(msg, pk, sig):
    if len(sig) not in (31,60):
        raise ValueError("bad length")
    h, s1 = unpack(pk), unpack(sig[:29])
    forward = list(evaluate(s1))
    prods = [x*y for x,y in zip(forward,h)]
    product = inverse(prods)
    if len(sig) == 60 and unpack(sig[31:]) != product:
        raise ValueError("product")
    z = point("shake", msg, sig[29:31])
    return norm(s1) + norm(c-p for c,p in zip(z, product)), forward, prods, product, z


def transaction(source, direct):
    prefix = "falcon_512_shake"+("_direct" if direct else "")
    msg = int(re.search(rf"{prefix.upper()}_TX_HASH: felt252 = (0x[0-9a-f]+);", source).group(1),16)
    def values(field):
        chunk = re.search(rf"fn {prefix}_{field}\(\).*?array!\[(.*?)\]",source, re.S).group(1)
        return [int(v, 16) for v in re.findall(r"0x[0-9a-f]+",chunk)]
    count, *pk = values("constructor")
    sig = values("signature")
    if count != len(pk) or count != 29 or len(sig) != (31 if direct else 60):
        raise ValueError("fixture format")
    return msg, pk, sig


def cairo_array(words, typ):
    return "array!["+",".join(str(x)+"_"+typ for x in words)+"]"


def code(source):
    pieces = ["""use pqbench_falcon_512::{Falcon512ShakeDirectVerifier, Falcon512ShakeVerifier};
use pqbench_falcon_512::hashing::hash_to_point::hash_to_point_shake_512;
use pqbench_ntt::falcon512::{PRODUCT_BITS, PRODUCT_BOUND_FELT, config};
use pqbench_ntt::{intt, ntt_falcon512_fast_u16_unchecked};
"""]
    norms = {}
    for direct in (False, True):
        mode = "direct" if direct else "hint"
        msg, pk, sig = transaction(source, direct)
        value, forward, prods, product, z = validate(msg, pk, sig)
        bad = validate(msg ^ 1, pk, sig)[0]
        if not value <= 34034726 < bad:
            raise ValueError("invalid transaction decision")
        norms[mode] = dict(valid=value, wrong_hash=bad)
        verifier = "Falcon512ShakeDirectVerifier" if direct else "Falcon512ShakeVerifier"
        pieces.append(f"""
#[test]
#[available_gas(500000000)]
fn transaction_{mode}() {{
    let pk = {cairo_array(pk,'felt252')};
    let sig = {cairo_array(sig,'felt252')};
    assert!({verifier}::verify({msg}, pk.span(), sig.span()));
    assert!(!{verifier}::verify({msg ^ 1}, pk.span(), sig.span()));
}}

#[test]
#[available_gas(500000000)]
fn coefficients_{mode}() {{
    let x = {cairo_array(unpack(sig[:29]),'u16')};
    let computed = ntt_falcon512_fast_u16_unchecked(x.span());
    assert!(computed.span() == {cairo_array(forward,'u16')}.span());
    let p = {cairo_array(prods,'felt252')};
    let inv = intt(p.span(), PRODUCT_BITS, PRODUCT_BOUND_FELT, @config());
    assert!(inv.span() == {cairo_array(product,'felt252')}.span());
    let z = hash_to_point_shake_512({msg}, {sig[29]}, {sig[30]}).unwrap();
    assert!(z.span() == {cairo_array(z,'u16')}.span());
}}
""")
    return "".join(pieces), norms


def main():
    repo, jezero, cache, dest, *compilers = [Path(x).resolve() for x in sys.argv[1:]]
    if len(compilers) < 2:
        raise ValueError("supply at least two compilers")
    dest.mkdir(parents=True, exist_ok=False)
    src = dest/"src"
    inputs = project(repo, jezero, src, cache)
    path = str(Path(ROOT).parent/"snforge/tests/signers/vectors.cairo")
    fixture = run("git","show",PIN+":"+path, cwd=repo)
    generated, norms = code(fixture.decode())
    probe = src/"probe/lib.cairo"
    probe.write_text(generated)
    config = src/"test/cairo_project.toml"
    with config.open("a") as f:
        f.write('[config.override.probe.dependencies.pqbench_ntt]\ndiscriminator = "pqbench_ntt"\n')
    for p in (probe,config):
        inputs[str(p.relative_to(src))] = sha256(p.read_bytes()).hexdigest()
    result = dict(perseverance=PIN, jezero=JEZERO, path=path,
                  fixture=sha256(fixture).hexdigest(), norms=norms, inputs=inputs, runs=[])
    for compiler in compilers:
        initial = identity(compiler)
        args = ["target/release/cairo-test","--starknet","--print-resource-usage","-f","probe::",src/"test"]
        raw = subprocess.check_output(args,cwd=compiler,env=dict(ENV,RUST_MIN_STACK="67108864"),text=True)
        print(raw,flush=True)
        if "test result: ok. 4 passed; 0 failed; 0 ignored;" not in raw or identity(compiler)!=initial:
            raise ValueError("decision mismatch or compiler changed")
        result["runs"].append(dict(compiler=initial, log=raw))
    (dest/"differential.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    main()
