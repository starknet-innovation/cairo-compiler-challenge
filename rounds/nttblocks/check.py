"""Check both full verification receipts, all pilot costs and ordered VM events."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import gzip
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "spancopy"))
from replay import inspect
from review import require
from measure import COST


def transcript(side, results):
    blob = gzip.decompress((HERE / f"{side}-events.json.gz").read_bytes())
    data = json.loads(blob)
    tests = data["tests"]
    expected = {"probe::full_shake_direct", "probe::full_blake_direct"}
    require(set(tests) == expected, "direct trace coverage")
    lanes = {"intt::{loop#2}": 4}
    for i in (0, 1):
        for j in (0, 1):
            lanes[f"split_level::{{loop#{i}}}::{{loop#{j}}}"] = 2 if j == 0 else 4
    widths = Counter(site["fn"].split("engine::")[1] for site in data["sites"].values()
                     if site["op"] == "withdraw")
    require(widths == {k: 1 if side == "before" else v for k,v in lanes.items()}, "unroll width")
    ordered = {}
    for test in sorted(tests):
        run = tests[test]
        require(run["steps"] == results[test.removeprefix("probe::")]["steps"], "trace steps")
        visits = [data["sites"][str(pc)] for pc in run["visits"]]
        counts = Counter(site["op"] for site in visits)
        require(counts == dict(withdraw=2559, append=6656, pop=2432, multi=1535,
                               recursive=2048 if side == "before" else 656), "wrong VM visits")
        ordered[test] = [(site["fn"], site["libfunc"]) for site in visits if site["op"] != "recursive"]
    return ordered


def trials():
    for idx, expected in [(1, 185932), (2, 177762), (3, 171892)]:
        text = gzip.decompress((HERE / f"pilots/{idx}.log.gz").read_bytes()).decode()
        costs = {name: int(steps) for name, _, steps, *_ in COST.findall(text)}
        require("test result: ok. 4 passed; 0 failed;" in text, "failed pilot")
        require(costs == {"probe::full_blake_direct": expected, "probe::full_blake_hint": 90271,
                          "probe::full_shake_direct": expected + 167347,
                          "probe::full_shake_hint": 257618}, "pilot drift")
    for side in ("before", "after"):
        text = gzip.decompress((HERE / f"{side}-fixture.log.gz").read_bytes()).decode()
        require("test result: ok. 5 passed; 0 failed;" in text, "fixture failed")
        require(all(f"test blocks::{name} ... ok" in text for name in [
            "check_every_tail", "both_destinations", "short_on_second_iteration",
            "short_on_first_iteration", "empty_stops_before_extra_read"]), "fixture coverage")
    report = subprocess.check_output(["lean", "-DwarningAsError=true", HERE / "Pair.lean"], text=True)
    require("sorryAx" not in report and report.count("depends on axioms") == 3, "proof drift")


def check_reductions(results):
    path = HERE.parent / "nttloops/review.py"
    spec = spec_from_file_location("reductions", path)
    verifier = module_from_spec(spec)
    spec.loader.exec_module(verifier)
    before = json.loads(gzip.decompress((HERE.parent / "spancopy/trace.json.gz").read_bytes()))
    after = json.loads(gzip.decompress((HERE / "reductions.json.gz").read_bytes()))
    expected, _ = verifier.verify("ntt", before)
    actual, counts = verifier.verify("ntt", after)
    require(actual == expected, "ordered division transcript changed")
    for case, row in counts.items():
        require(results[case.removeprefix("probe::")]["steps"] == row["steps"], "reduction steps")
    require(len(verifier.certify(after)) == 10, "inverse CASM narrowing changed")
    print("5,120 ordered division witnesses and ten CASM instruction windows checked")


def main():
    trials()
    previous, before, old = inspect(HERE.parent / "spancopy/measured")
    measured, after, new = inspect(HERE / "measured")
    require(previous["tools"]["A"] == measured["tools"]["A"], "stock tools changed")
    require(before["A"] == after["A"] and previous["inputs"] == measured["inputs"], "input drift")
    require(previous["tools"]["B"]["commit"] == "a0e88d944c031ddf871bac1dac92670201d3bfb6", "parent")
    require(measured["tools"]["B"]["commit"] == "9d3cacdaec13a8d385b0582291efd557f1e4c375", "candidate")
    require(transcript("before", before["B"]) == transcript("after", after["B"]), "order changed")
    check_reductions(after["B"])
    print("13,182 charge/read/append visits match per direct call, recursive calls 2,048 -> 656")
    costs = Counter()
    for name, prior in before["B"].items():
        now = after["B"][name]
        for key in ("builtins", "holes", "syscalls"):
            require(now[key] == prior[key], f"{key} changed in {name}")
        costs[prior["steps"] - now["steps"], prior["gas"] - now["gas"]] += 1
        if name.endswith("_hint"):
            require(now == prior, "hint change")
    require(costs == Counter({(0,0): 34, (11088,1108800): 10}), "unexpected execution delta")
    print("Savings vs a0e88d944", costs)
    delta = old - new
    require(sum(old.values()) == 114548 and sum(new.values()) == 103460, "INTT drift")
    require(sum(delta.values()) == 11088 and len(delta) == 5, "affected loops")
    print("Inverse-loop savings", delta)
    a = json.loads((HERE.parent / "spancopy/measured/classes.json").read_text())
    b = json.loads((HERE / "measured/classes.json").read_text())
    require(a["A"] == b["A"], "stock class drift")
    for name, cls in b["B"].items():
        prev = a["B"][name]
        if name.endswith("_hint"):
            require(cls == prev, "hint classes changed")
        else:
            print(name, {k: cls[k] - prev[k] for k in ("sierra_words", "casm_words")})
    if len(sys.argv) > 1:
        import os
        import tempfile
        from observe import observe, link
        parent, candidate, project = (Path(p).resolve() for p in sys.argv[1:])
        inputs = {f.relative_to(project.parent).as_posix(): sha256(f.read_bytes()).hexdigest()
                  for f in project.parent.rglob("*") if f.is_file()}
        require(project.name == "test" and inputs == measured["inputs"], "source mismatch")
        for side, tree, meta in [("before", parent, previous), ("after", candidate, measured)]:
            require(not subprocess.check_output(["git","status","--porcelain"], cwd=tree), "dirty tree")
            tree_id = subprocess.check_output(["git","rev-parse","HEAD^{tree}"], cwd=tree, text=True)
            require(tree_id.strip() == meta["tools"]["B"]["tree"], "tree mismatch")
            raw = gzip.decompress((HERE / f"{side}-events.json.gz").read_bytes())
            require(observe(tree, project) == raw, "changed VM trace")
        with tempfile.TemporaryDirectory() as temp:
            probe = Path(temp) / "probe"
            link(candidate, probe, driver=HERE.parent / "nttloops/Trace.rs",
                 extra=("cairo_lang_runner", "cairo_lang_casm"))
            env = dict(os.environ, RUST_MIN_STACK="67108864", RAYON_NUM_THREADS="1")
            raw = subprocess.check_output([probe, project], cwd=candidate, env=env)
            require(raw == gzip.decompress((HERE / "reductions.json.gz").read_bytes()),
                    "changed division trace")


if __name__ == "__main__":
    main()
