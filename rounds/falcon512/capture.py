"""Retain the raw scoped VM statement counts for reproducible attribution."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys

from workload import HERE, PIN, JEZERO, project
from oracle import check

sys.path.insert(0, str(HERE.parent/"flow"))
from measure import ENV, digest, host, revision

TOOLS = ("cairo-test", "starknet-compile", "starknet-sierra-compile")


def identity(path):
    return dict(**revision(path), tools={t:digest(path/"target/release"/t) for t in TOOLS})


def run(args):
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    trees = {"A": args.stock.resolve(), "B":args.compiler.resolve()}
    tools = {arm: identity(path) for arm, path in trees.items()}
    src = dest/"source"
    inputs = project(args.perseverance, args.jezero, src, args.cache)
    oracles = {mode:check(src, mode) for mode in ("shake","blake")}
    proof = dict(host=host(), tools=tools, inputs=inputs, oracles=oracles,
                 perseverance=PIN, jezero=JEZERO, runs={},
                 scripts={name:digest(HERE/name) for name in
                          ["capture.py", "workload.py", "oracle.py", "classes.py", "classes.cjs"]})
    for label, order in (("control","AAAA"), ("one","ABBA"), ("two","ABBA")):
        proof["runs"][label] = []
        for i, arm in enumerate(order):
            print(label, i, arm, flush=True)
            tree = trees[arm]
            command = [tree/"target/release/cairo-test", "--starknet", "--print-resource-usage",
                       "-f","probe::","--run-profiler","scoped", src/"test"]
            env = dict(ENV, RUST_MIN_STACK="67108864")
            env.pop("CARGO_MANIFEST_DIR", None)
            raw = subprocess.check_output(command, cwd=tree, env=env)
            if b"test result: ok. 44 passed; 0 failed; 0 ignored;" not in raw:
                raise ValueError(raw[-300:])
            filename = f"{label}-{i}-{arm}.log.gz"
            (dest/filename).write_bytes(gzip.compress(raw, mtime=0))
            proof["runs"][label].append(dict(arm=arm, file=filename, sha256=digest(dest/filename)))
    if tools != {arm: identity(path) for arm, path in trees.items()}:
        raise ValueError("Build changed")
    if inputs != {str(p.relative_to(src)):digest(p) for p in src.rglob("*") if p.is_file()}:
        raise ValueError("Inputs changed")
    (dest/"capture.json").write_text(json.dumps(proof, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    for item in ("stock","compiler","perseverance","jezero","cache","output"):
        p.add_argument(item,type=Path)
    run(p.parse_args())
