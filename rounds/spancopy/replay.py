"""Cross-check the copy pass against the preceding modulus-only receipt."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import gzip
import json
import os
import tempfile
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FALCON = HERE.parent / "falcon512"
sys.path.insert(0, str(FALCON))
from review import require, review


def components(raw, case):
    # Account each scope row once, at its innermost engine loop.
    totals = Counter()
    for row in gzip.decompress(raw).decode().splitlines():
        if row.startswith("probe::" + case + ";") and ";pqbench_ntt::engine::intt" in row:
            stack, cost = row.rsplit(" ", 1)
            frames = re.findall(r";pqbench_ntt::engine::(\w+(?:::\{loop#\d+\})*)", stack)
            totals[frames[-1]] += int(cost)
    return totals


def inspect(folder):
    meta = json.loads((folder / "capture.json").read_text())
    results = review(folder)
    row = meta["runs"]["one"][1]
    path = folder / row["file"]
    if not path.is_file():
        path = FALCON / "logs" / (row["sha256"] + ".gz")
    costs = {}
    for case in ("full_blake_direct", "full_shake_direct"):
        trace = components(path.read_bytes(), case)
        require(sum(trace.values()) == results["B"][case]["profile"]["inverse"], "partial INTT")
        costs[case] = trace
    require(costs["full_shake_direct"] == costs["full_blake_direct"], "INTT differs")
    return meta, results, costs["full_blake_direct"]


def verify_reductions(candidate):
    previous = HERE.parent / "nttloops"
    spec = spec_from_file_location("reductions", previous / "review.py")
    verifier = module_from_spec(spec)
    spec.loader.exec_module(verifier)
    original = json.loads(gzip.decompress((previous / "ntt.json.gz").read_bytes()))
    data = json.loads(gzip.decompress((HERE / "trace.json.gz").read_bytes()))
    prior, _ = verifier.verify("ntt", original)
    current, counts = verifier.verify("ntt", data)
    require(prior == current, "ordered reductions changed")
    for name, count in counts.items():
        require(count["steps"] == candidate[name.removeprefix("probe::")]["steps"], "sidecar cost")
    require(len(verifier.certify(data)) == 10, "CASM windows")
    print("Matching transcript for 5,120 live reductions and ten checked CASM windows")


def check_fixture():
    for side in ("before", "after"):
        text = gzip.decompress((HERE / f"fixture-{side}.log.gz").read_bytes()).decode()
        require("test result: ok. 4 passed; 0 failed; 0 ignored" in text, "fixture failure")
        require("copy::mutate::{loop#0}" in text, "owned destination was removed")
        require(("copy::first::{loop#0}" in text) == (side == "before"), "copy elimination")
    print("Subspan, empty panic, field wrap and retained ownership cases passed")


def repeat(tree, project, measured):
    sys.path.insert(0, str(HERE.parent / "regions/contracts"))
    from link import link
    require(project.name == "test", "expected generated test path")
    inputs = {p.relative_to(project.parent).as_posix(): sha256(p.read_bytes()).hexdigest()
              for p in project.parent.rglob("*") if p.is_file()}
    require(inputs == measured["inputs"], "test project drift")
    tree_id = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=tree, text=True).strip()
    require(tree_id == measured["tools"]["B"]["tree"], "compiler drift")
    require(not subprocess.check_output(["git","status","--porcelain"], cwd=tree), "dirty tree")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "probe"
        link(tree, exe, driver=HERE.parent / "nttloops/Trace.rs",
             extra=("cairo_lang_runner","cairo_lang_casm"))
        env = dict(os.environ, RUST_MIN_STACK="67108864", RAYON_NUM_THREADS="1")
        trace = subprocess.check_output([exe, project], cwd=tree, env=env)
        require(gzip.decompress((HERE / "trace.json.gz").read_bytes()) == trace, "trace drift")


def main():
    lean = subprocess.check_output(["lean", "-DwarningAsError=true", HERE / "Copy.lean"], text=True)
    require("sorryAx" not in lean and lean.count("depends on axioms") == 2, "proof drift")
    check_fixture()
    previous, before, old = inspect(FALCON / "ntt")
    measured, after, new = inspect(HERE / "measured")
    require(measured["tools"]["B"]["commit"] == "a0e88d944c031ddf871bac1dac92670201d3bfb6",
            "unexpected candidate compiler")
    verify_reductions(after["B"])
    classes = json.loads((HERE / "measured/classes.json").read_text())
    base = json.loads((FALCON / "ntt/classes.json").read_text())
    require(base["A"] == classes["A"], "stock class drift")
    for name, now in classes["B"].items():
        old_class = base["B"][name]
        if name.endswith("_hint"):
            require(old_class == now, "hint class changed")
        else:
            print(name, "word deltas", {key: now[key] - old_class[key]
                                         for key in ("sierra_words", "casm_words")})
    if len(sys.argv) != 1:
        tree, project = (Path(p).resolve() for p in sys.argv[1:])
        repeat(tree, project, measured)
    require(before["A"] == after["A"], "stock drift")
    require(previous["tools"]["A"] == measured["tools"]["A"], "stock tools changed")
    require(previous["inputs"] == measured["inputs"], "project drift")
    require(old["intt::{loop#0}"] == 7694 and new["intt::{loop#0}"] == 0, "copy mismatch")
    pilot = (HERE / "pilot-no-credit.log.gz").read_bytes()
    require(sum(components(pilot, "full_blake_direct").values()) == 128148, "pilot drift")
    for idx, expected in enumerate([9840, 10368]):
        name = "split_level::{loop#" + str(idx) + "}::{loop#1}"
        require(old[name] == new[name] == expected, "half-block drain mismatch")
    print("Inverse transform", sum(old.values()), "->", sum(new.values()))
    deltas = Counter()
    for name, prior in before["B"].items():
        curr = after["B"][name]
        def cost(row):
            return (row["steps"], row["gas"], row["builtins"].get("range_check_builtin", 0), row["holes"])
        deltas[tuple(a - b for a,b in zip(cost(prior), cost(curr)))] += 1
        require(prior["syscalls"] == curr["syscalls"], "syscalls changed")
        require(all(x >= y for x,y in zip(cost(prior),cost(curr))), name)
        if name.endswith("_hint"):
            require(prior == curr, "hint drift")
    require(deltas == Counter({(7710, 806910, 513, 0): 10, (0, 0, 0, 0): 34}),
            "unexpected change to execution counters")
    print("Savings vs invariant-divisor compiler", deltas)


if __name__ == "__main__":
    main()
