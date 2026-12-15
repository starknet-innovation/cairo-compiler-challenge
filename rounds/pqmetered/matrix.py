"""Repeat interleaved full Falcon-512 comparisons, preserving raw resource logs."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROUNDS = HERE.parent
BASE = ROUNDS / "falcon512/ntt"
sys.path.insert(0, str(ROUNDS))
from spanpolicy.capture import ENV, check, digest, host, probes, read, reference
from measure import revision
sys.path.insert(0, str(BASE.parent))
from differential import code
from workload import PIN, ROOT

STOCK = "5972a12ede7ef3e197da187f10c5ff20ca47278b"
MERGE = "5dc08c62ab1aa82dae189f4433342c710b54ce2e"
MODES = ("stock", "default", "on")
ORDER = [[MODES[0], mode, mode, MODES[0]] for mode in MODES[1:]] * 2


def run(command, cwd):
    env = dict(ENV, RUST_MIN_STACK="67108864")
    env.pop("CARGO_MANIFEST_DIR", None)
    return subprocess.check_output(command, cwd=cwd, env=env)


def manifest(root):
    return {str(p.relative_to(root)): digest(p) for p in root.rglob("*") if p.is_file()}


def identity(stock, tree, tools, src):
    info = dict(stock=revision(stock), candidate=revision(tree))
    check(info["stock"]["commit"] == STOCK and info["candidate"]["commit"] == MERGE,
          "wrong compiler")
    info["tools"] = {name: digest(path) for name, path in [
        ("stock", stock / "target/release/cairo-test"), ("test", tools / "test"),
        ("export", tools / "export"), ("compile", tree / "target/release/starknet-sierra-compile")]}
    info["inputs"] = manifest(src)
    check(info["inputs"] == read(BASE / "capture.json")["inputs"], "changed source")
    return info


def invoke(mode, stock, tree, tools, src):
    selection = ["--starknet", "--print-resource-usage", "-f", "probe::", src / "test"]
    if mode == "stock":
        return run([stock / "target/release/cairo-test", *selection], stock)
    check(mode in MODES[1:], "unexpected policy")
    return run([tools / "test", mode, src / "test", "--starknet", "probe::"], tree)


def stock_reference():
    row = read(BASE / "capture.json")["runs"]["one"][0]
    path = BASE.parent / "logs" / (row["sha256"] + ".gz")
    check(row["arm"] == "A" and digest(path) == row["sha256"], "stock reference")
    return probes(gzip.decompress(path.read_bytes()).decode())


def save(data, file):
    with file.open("x") as out:
        json.dump(data, out, sort_keys=True, indent=2)
        out.write("\n")


def main(stock, tree, tools, src, dest):
    info = identity(stock, tree, tools, src)
    archived = stock_reference()
    info.update(host=host(), runs=[], source_sha256=digest(HERE / "matrix.py"))
    logs = dest / "logs"
    logs.mkdir(parents=True)
    rows = {}
    for i, group in enumerate(ORDER):
        seq = []
        for mode in group:
            print(i, mode, flush=True)
            raw = invoke(mode, stock, tree, tools, src)
            data = probes(raw.decode())
            check(data == rows.setdefault(mode, data), "unstable counters")
            check(data.keys() == archived.keys(), "different tests")
            if mode == "stock":
                check(data == archived, "stock delta")
            payload = gzip.compress(raw, mtime=0)
            key = sha256(payload).hexdigest()
            (logs / (key + ".gz")).write_bytes(payload)
            seq.append(dict(mode=mode, sha256=key))
        info["runs"].append(seq)
    check(identity(stock, tree, tools, src) == {k:info[k] for k in
          ("stock", "candidate", "tools", "inputs")}, "changed tools or inputs")
    save(info, dest / "matrix.json")


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:]))
