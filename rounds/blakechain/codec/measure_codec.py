"""Repeat stock and codec-only executions using the opcode audit observers."""
import argparse
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from audit import NAMES, check, inspect, materialize, digest, host, PIN, PINS
from measure import diff

PATCH = HERE / "codec.patch"
BT = "validate_blake2s_invoke_with_the_reference_signature"


def project(jezero, dest, patched):
    dest.mkdir()
    hashes = materialize(jezero, dest)
    if patched:
        subprocess.run(["git", "apply", "-p3", PATCH], cwd=dest, check=True)
        check([k for k, v in hashes.items() if digest(dest/k) != v] == ["src/codec.cairo"],
              "codec unexpectedly unchanged or other files modified")
        hashes["src/codec.cairo"] = digest(dest/"src/codec.cairo")
    return hashes


def compare(jezero, drivers, folder, output):
    sources = {}
    tools = {}
    results = {}
    receipts = []
    baselines = json.loads((HERE.parent/"audit.json").read_text())
    check(baselines["revisions"] == PINS and baselines["jezero"] == PIN, "source revisions")
    for label, arm in (("stock", "stock"), ("main", "main"), ("patched", "main"),
                       ("stock_patched", "stock")):
        sources[label] = project(jezero, folder/label, "patched" in label)
        dest = folder/(label+"-out")
        dest.mkdir()
        for program in ("observe", "export"):
            check(digest(drivers/arm/program) == baselines["drivers"][arm][program], "tool")
            (dest/program).symlink_to(drivers/arm/program)
        tools[label] = arm
    check(sources["stock"] == sources["main"] == baselines["inputs"], "inputs")
    check(sources["patched"] == sources["stock_patched"], "different patches")
    order = ["stock", "stock"]
    for a, b in (("stock", "patched"), ("main", "patched"), ("stock", "stock_patched")):
        order += [a, b, b, a] * 2
    for label in order:
        arm = tools[label]
        tree = drivers.parent.parent / ("chainstock" if arm == "stock" else "chaincompiler")
        dest = folder/(label+"-out")
        data = inspect(dest, folder/label, jezero, tree)
        if arm == label:
            check(data == baselines["results"][arm], "baseline mismatch")
        check(results.setdefault(label,data) == data, "unstable deterministic counters")
        for k in ("abi", "entries"):
            check(data[k] == baselines["results"]["stock"][k], "contract change")
        blob = json.dumps(data, sort_keys=True).encode()
        receipts.append([label,hashlib.sha256(blob).hexdigest()])
        print(label, data["traces"][BT]["counters"]["steps"], flush=True)
    result = dict(revisions=PINS, tools=tools, inputs=sources["stock"], jezero=PIN,
                  codec=sources["patched"]["src/codec.cairo"], patch=digest(PATCH), machine=host(),
                  samples=receipts, results=results, drivers=baselines["drivers"],
                  audit=digest(HERE.parent/"audit.json"), measure=digest(Path(__file__)))
    with output.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jezero", type=Path)
    parser.add_argument("drivers", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        compare(args.jezero.resolve(), args.drivers.resolve(), Path(tmp), args.dest)
