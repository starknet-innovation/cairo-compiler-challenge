"""Check all hashes, file lengths and account interfaces against deployable class JSON."""
import json
import subprocess

from workload import HERE, VARIANTS, sha256


def linker(compiler, dest):
    deps = compiler / "target/release/deps"
    cmd = ["rustc", HERE/"hashes.rs", "--edition", "2024", "-L", f"dependency={deps}"]
    for name in ("cairo_lang_starknet_classes", "serde_json"):
        lib, = deps.glob(f"lib{name}-*.rlib")
        cmd.extend(["--extern",f"{name}={lib}"])
    subprocess.run([*cmd, "-o", dest], cwd=compiler, check=True)


def check(arm, path, checker):
    result = {}
    for name in VARIANTS:
        cls = path / "classes" / arm / name
        hashes = json.loads((path / f"{arm}-{name}.json").read_text())
        sierra = cls / f"{name}.contract_class.json"
        casm = cls / f"{name}.compiled_contract_class.json"
        for file, key in [(sierra,"sierra_sha256"), (casm,"casm_sha256")]:
            if sha256(file.read_bytes()).hexdigest() != hashes[key]:
                raise ValueError(f"Mutated class {file}")
        si = json.loads(sierra.read_bytes())
        ca = json.loads(casm.read_bytes())
        actual = {
            "path": f"pq_accounts::accounts::{VARIANTS[name][2]}::Falcon512{VARIANTS[name][1]}Account",
            "casm_words": len(ca["bytecode"]), "sierra_words": len(si["sierra_program"]),
            "abi_sha256": sha256(json.dumps(si["abi"], sort_keys=True).encode()).hexdigest(),
            "selectors": {k: [item["selector"] for item in rows]
                          for k, rows in si["entry_points_by_type"].items()},
        }
        if any(hashes[k] != v for k, v in actual.items()):
            raise ValueError(f"Class metadata mismatch {name}")
        pair = subprocess.check_output([checker, casm], text=True).split()
        if pair != [hashes[k] for k in ("compiled_class_hash","legacy_compiled_class_hash")]:
            raise ValueError(f"Rust/JS compiled class hash mismatch {name} {pair}")
        result[name] = hashes
    return result
