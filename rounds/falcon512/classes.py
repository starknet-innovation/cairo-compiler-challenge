"""Build actual account artifacts outside cfg(test) and preserve both hash versions."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from workload import VARIANTS, HERE


def build(compiler, src, out, jezero, name):
    _, scheme, module = VARIANTS[name]
    path = f"pq_accounts::accounts::{module}::Falcon512{scheme}Account"
    out.mkdir(parents=True, exist_ok=False)
    sierra = out / f"{name}.contract_class.json"
    casm = out / f"{name}.compiled_contract_class.json"
    env = dict(os.environ, RAYON_NUM_THREADS="1", RUST_MIN_STACK="67108864")
    release = compiler / "target/release"
    subprocess.run([release / "starknet-compile", "--allow-warnings", "--contract-path",
                    path, src / "account", sierra], cwd=compiler, env=env, check=True)
    subprocess.run([release / "starknet-sierra-compile", sierra, casm],
                   cwd=compiler, env=env, check=True)
    s = json.loads(sierra.read_text())
    c = json.loads(casm.read_text())
    hash_tool = HERE / "classes.cjs"
    sdk = jezero / "bindings/ts/node_modules/starknet"
    hashes = json.loads(subprocess.check_output(["node", hash_tool, sdk, sierra, casm]))
    return {
        "path": path, "sierra_words": len(s["sierra_program"]), "casm_words": len(c["bytecode"]),
        "sierra_sha256": sha256(sierra.read_bytes()).hexdigest(),
        "casm_sha256": sha256(casm.read_bytes()).hexdigest(),
        "abi_sha256": sha256(json.dumps(s["abi"], sort_keys=True).encode()).hexdigest(),
        "selectors": {k:[x["selector"] for x in v] for k,v in s["entry_points_by_type"].items()},
        **hashes,
    }


if __name__ == "__main__":
    import sys
    print(json.dumps(build(*(Path(p).resolve() for p in sys.argv[1:5]),sys.argv[5]),indent=2))
