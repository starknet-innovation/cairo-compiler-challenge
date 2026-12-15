"""Materialize unmodified, version-locked account sources and explicit test cases."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
PIN = "5343a76c2c725b664b13525823ddb5e19190141b"
JEZERO = "43eb5c4cdb424fe5ca18fadb52fbabe0d2b13aeb"
ROOT = "tests/support/devnet-fixture/pq/cairo-pq-verifiers"
IMPORTS = "1dbf8982484a6a085a143f2352dfbc716261c50c60551eb03bff5f0167260ad9"
CRATES = {
    "pqbench_interface": "crates/bench_interface/src",
    "pqbench_ntt": "crates/ntt/src",
    "pqbench_falcon_512": "crates/falcon_512/src",
    "pqbench_ecdsa_stark": "crates/ecdsa_stark/src",
    "pq_accounts": "pq-accounts/contracts/src",
}
VARIANTS = {
    "shake_direct": ("shake", "ShakeDirect", "falcon_512_shake_direct"),
    "shake_hint": ("shake", "Shake", "falcon_512_shake"),
    "blake_direct": ("blake", "Direct", "falcon_512_direct"),
    "blake_hint": ("blake", "", "falcon_512"),
}


def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd)


def project(perseverance, jezero, out, cache):
    """Two projects share the same dependency files. Only tests include probes."""
    out.mkdir(parents=True, exist_ok=False)
    sources = run("git", "ls-tree", "-r", "--name-only", PIN, "--", ROOT, cwd=perseverance)
    for src in sources.decode().splitlines():
        if src.endswith(".cairo"):
            dest = out / Path(src).relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(run("git", "show", PIN + ":" + src, cwd=perseverance))
    fixture = out / CRATES["pqbench_falcon_512"] / "fixtures/shake.cairo"
    if fixture.read_bytes() != run("git", "show", JEZERO+":vectors/falcon/shake.cairo", cwd=jezero):
        raise ValueError("Jezero fixture differs")
    archive, = cache.glob("registry/dl/*/corelib_imports-0.1.3.tar.zst")
    if sha256(archive.read_bytes()).hexdigest() != IMPORTS:
        raise ValueError("Unexpected corelib_imports archive")
    blob = run("tar", "-xOf", str(archive.resolve()), "corelib_imports-0.1.3/src/lib.cairo")
    (out/"imports").mkdir()
    (out/"imports/lib.cairo").write_bytes(blob)
    (out/"probe").mkdir()
    (out/"probe/lib.cairo").write_text(tests())
    for name in ("account", "test"):
        config = out / name / "cairo_project.toml"
        config.parent.mkdir()
        crates = dict(CRATES, corelib_imports="imports")
        if name == "test":
            crates["probe"] = "probe"
        dependencies = {
            "pqbench_ntt": ("corelib_imports",),
            "pqbench_falcon_512": ("corelib_imports", "pqbench_interface", "pqbench_ntt"),
            "pqbench_ecdsa_stark": ("pqbench_interface",),
            "pq_accounts": ("pqbench_interface", "pqbench_ecdsa_stark", "pqbench_falcon_512"),
            "probe": ("pqbench_falcon_512", "pq_accounts"),
        }
        config.write_text(
            "[crate_roots]\n" + "".join(f'{k} = "../{v}"\n' for k, v in crates.items()) +
            '[config.global]\nedition = "2024_07"\n'
            '[config.override.corelib_imports]\nedition = "2023_10"\n'
            + "".join(
                f'[config.override.{name}]\nedition = "2024_07"\n'
                + "".join(f"[config.override.{name}.dependencies.{dep}]\ndiscriminator = \"{dep}\"\n" for dep in deps)
                for name, deps in dependencies.items() if name in crates
            )
        )
    return {str(p.relative_to(out)):sha256(p.read_bytes()).hexdigest()
            for p in sorted(out.rglob("*")) if p.is_file()}


def tests():
    sections = ["""use starknet::testing::{set_signature, set_transaction_hash, set_version,
    set_account_contract_address, set_contract_address, set_caller_address};
use pqbench_falcon_512::fixtures::{blake, shake};
use pq_accounts::utils::interface::{IPqAccountDispatcher, IPqAccountDispatcherTrait};

fn replace(values: Span<felt252>, index: u32, value: felt252) -> Array<felt252> {
    let mut out = array![];
    let mut i = 0;
    for x in values {
        out.append(if i == index { value } else { *x });
        i += 1;
    }
    out
}
"""]
    for name, (hash_fn, scheme, module) in VARIANTS.items():
        verifier = f"Falcon512{scheme}Verifier"
        account = f"Falcon512{scheme}Account"
        n = 31 if name.endswith("_direct") else 60
        sections.append(f"""
use pqbench_falcon_512::{verifier};
use pq_accounts::accounts::{module}::{account};

#[test]
#[available_gas(500000000)]
fn full_{name}() {{
    let pk = {hash_fn}::public_key();
    let sig = {hash_fn}::signature();
    assert!({verifier}::verify({hash_fn}::msg(), pk.span(), sig.span().slice(0, {n})));
}}

#[test]
#[available_gas(500000000)]
fn account_{name}() {{
    set_contract_address(42.try_into().unwrap());
    set_caller_address(0.try_into().unwrap());
    set_account_contract_address(42.try_into().unwrap());
    set_version(3);
    set_transaction_hash({hash_fn}::msg());
    let sig = {hash_fn}::signature();
    set_signature(sig.span().slice(0, {n}));
    let mut data = array![];
    {hash_fn}::public_key().serialize(ref data);
    let (contract_address, _) = starknet::syscalls::deploy_syscall(
        {account}::TEST_CLASS_HASH.try_into().unwrap(), 0, data.span(), false,
    ).unwrap();
    set_account_contract_address(contract_address);
    let dispatcher = IPqAccountDispatcher {{ contract_address }};
    assert_eq!(dispatcher.__validate__(array![]), starknet::VALIDATED);
}}
""")
        cases = {
            "wrong_message": ("msg + 1", "pk", "sig"),
            "wrong_key": ("msg", "replace(pk, 0, 0).span()", "sig"),
            "bad_coeff": ("msg", "pk", "replace(sig, 0, 0).span()"),
            "bad_key_encoding": ("msg", f"replace(pk, 28, {12289**8}).span()", "sig"),
            "bad_sig_encoding": ("msg", "pk", f"replace(sig, 0, {12289**9}).span()"),
            "oversized_salt": ("msg", "pk", f"replace(sig, 29, {2**160}).span()"),
            "short_key": ("msg", "pk.slice(0, 28)", "sig"),
            "short_sig": ("msg", "pk", f"sig.slice(0, {n-1})"),
        }
        if n == 60:
            cases["bad_product"] = ("msg", "pk", "replace(sig, 31, 0).span()")
        else:
            cases["extra_product"] = ("msg", "pk", "all_sig.span()")
        for case, inputs in cases.items():
            sections.append(f"""
#[test]
#[available_gas(500000000)]
fn reject_{name}_{case}() {{
    let msg = {hash_fn}::msg();
    let pk = {hash_fn}::public_key().span();
    let all_sig = {hash_fn}::signature();
    let {"_sig" if case == "extra_product" else "sig"} = all_sig.span().slice(0, {n});
    assert!(!{verifier}::verify({', '.join(inputs)}));
}}
""")
    return "".join(sections)


if __name__ == "__main__":
    import sys
    print(json.dumps(project(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]),
                             Path(sys.argv[4])), indent=2))
