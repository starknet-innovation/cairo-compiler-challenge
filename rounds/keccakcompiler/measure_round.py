"""Run release cairo-test with scoped profiling against an unchanged Falcon project."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pqmetered"))
from matrix import MERGE, check, digest, host, manifest, probes, read, run, save

PREVIOUS = HERE.parent / "pqmetered/measured"
TOOLS = ("cairo-test", "starknet-compile", "starknet-sierra-compile")


def identity(a, b, project):
    for tree in (a, b):
        check(run(["git", "rev-parse", "HEAD"], tree).decode().strip() == MERGE, "wrong base")
    check(not run(["git","diff", "HEAD"], a), "modified baseline")
    check(run(["git", "diff", "--binary", "HEAD"], b) == (HERE / "share.patch").read_bytes(),
          "candidate differs from patch")
    check(manifest(project) == read(PREVIOUS / "matrix.json")["inputs"], "changed source")
    return {arm:{name:digest(tree / "target/release" / name) for name in TOOLS}
            for arm,tree in [("A",a),("B",b)]}


def collect(a, b, project, tx, dest):
    tools = identity(a, b, project)
    check(manifest(tx) == read(PREVIOUS / "signers.json")["inputs"], "signer inputs")
    (dest / "logs").mkdir(parents=True)
    result = dict(host=host(), base=MERGE, patch=digest(HERE / "share.patch"), tools=tools,
                  scripts={n:digest(HERE/n) for n in ("measure_round.py","Materialize.lean")},
                  inputs=manifest(project), runs=[], signers={})
    for group in ["ABBA", "ABBA", "AB"]:
        for arm in group:
            tree = a if arm == "A" else b
            cmd = [tree / "target/release/cairo-test", "--starknet", "--print-resource-usage",
                   "-f", "probe::"]
            print(group, arm, flush=True)
            if group == "AB":
                raw = run([*cmd, tx / "test"], tree)
                result["signers"][arm] = raw.decode()
                continue
            raw = run([*cmd,"--run-profiler","scoped", project / "test"], tree)
            probes(raw.decode())
            compressed = gzip.compress(raw, mtime=0)
            key = sha256(compressed).hexdigest()
            (dest / "logs" / (key + ".gz")).write_bytes(compressed)
            result["runs"].append([arm,key])
    check(identity(a,b,project) == tools, "changed tools")
    check(manifest(tx) == read(PREVIOUS / "signers.json")["inputs"], "changed signer")
    save(result, dest / "capture.json")


if __name__ == "__main__":
    collect(*(Path(x).resolve() for x in sys.argv[1:]))
