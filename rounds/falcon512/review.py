"""Replay complete Falcon-512 receipts, counting each executed instruction at most once."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re

from capture import digest, HERE, PIN, JEZERO
from measure import COST
from workload import VARIANTS, tests, sha256

STOCK = "5972a12ede7ef3e197da187f10c5ff20ca47278b"
INTEGRATED = "953a81ec181d48684dd4ba1b85e6357a47274213"
EXPECTED = set(re.findall(r"^fn ((?:full|account|reject)_\w+)\(\)", tests(), flags=re.M))


def require(ok, why):
    if not ok:
        raise ValueError(why)


def attribute(name, rows, steps):
    """Inclusive dynamic counts. A loop or nested helper is charged once to its outer operation."""
    counts = Counter()
    for row in rows:
        path, weight = row.rsplit(" ", 1)
        weight = int(weight)
        frames = path.split(";")
        require(frames[0] == "probe::"+name and len(frames) >= 2 and weight > 0, "invalid frame")
        counts["scoped"] += weight
        if len(frames) < 3 or not frames[1].endswith("Verifier::verify"):
            continue
        counts["verify"] += weight
        if ";pqbench_ntt::engine::intt" in path:
            phase = "inverse"
        elif ";pqbench_ntt::falcon512_fast::ntt_falcon512_fast_u16_unchecked" in path:
            phase = "forward"
        elif ";pqbench_ntt::falcon512::config" in path:
            phase = "config"
        elif ";pqbench_falcon_512::hashing::hash_to_point::" in path:
            phase = "hash_to_point"
        elif ";pqbench_falcon_512::packing::" in path:
            phase = "unpack"
        else:
            phase = "other"
        require(phase != "other" or ";pqbench_ntt::" not in path, "unknown NTT call")
        counts[phase] += weight
        for component in ("split_level", "reduce_pass", "keccak_f1600"):
            if "::"+component in path:
                counts[component] += weight
    counts["ntt"] = counts["inverse"] + counts["forward"]
    counts["harness_and_runner"] = steps-counts["verify"]
    require(0 < counts["ntt"] < counts["verify"] <= counts["scoped"] <= steps, "trace mismatch")
    require(counts["hash_to_point"] and counts["unpack"] and counts["forward"], "missing work")
    require(bool(counts["inverse"]) == name.endswith("_direct"), "wrong inverse path")
    require(bool(counts["keccak_f1600"]) == name.startswith("full_shake"), "wrong hash")
    return dict(counts)


@lru_cache(None)
def parse(path, expected_digest):
    text = gzip.decompress(path.read_bytes()).decode()
    require("test result: ok. 44 passed; 0 failed; 0 ignored;" in text, "test failure")
    traces = {name: [] for name in EXPECTED}
    for line in text.splitlines():
        if line.startswith("probe::full_"):
            traces[line.split(";",1)[0].removeprefix("probe::")].append(line)
    result = {}
    for identifier, gas, steps, holes, builtins, calls in COST.findall(text):
        name = identifier.removeprefix("probe::")
        require(identifier == "probe::"+name and name not in result, "test name mismatch")
        row = dict(steps=int(steps), gas=int(gas), holes=int(holes),
                   builtins=json.loads("{"+builtins+"}"), syscalls=json.loads("{"+calls+"}"))
        if name.startswith("full_"):
            row["profile"] = attribute(name, traces[name], row["steps"])
        if name.startswith("account_"):
            require(row["syscalls"] == {"CallContract":1, "Deploy":1, "GetExecutionInfo":1,
                                        "StorageRead":88, "StorageWrite":58}, "account calls changed")
        else:
            require(not row["syscalls"], "unexpected syscalls")
        result[name] = row
    require(len(result) == 44 and result.keys() == EXPECTED, "incomplete decision matrix")
    return result


def review(folder):
    receipt = json.loads((folder/"capture.json").read_text())
    require(receipt["tools"]["A"]["commit"] == STOCK, "wrong benchmark parent")
    pins = {"integrated": INTEGRATED, "ntt": "b9d3ecdc0ec2ed0d00845d592dc7889651428fb0"}
    if folder.name in pins:
        require(receipt["tools"]["B"]["commit"] == pins[folder.name], "unexpected compiler pin")
    require(receipt["perseverance"] == PIN and receipt["jezero"] == JEZERO, "fixture pins")
    require(receipt["inputs"]["probe/lib.cairo"] == sha256(tests().encode()).hexdigest(), "probe drift")
    require(len(receipt["inputs"]) == 37, "missing input")
    require(set(receipt["scripts"]) == {"capture.py", "workload.py", "oracle.py",
                                         "classes.py", "classes.cjs"}, "missing driver")
    require(set(receipt["oracles"]) == {"shake", "blake"}, "missing oracle")
    for file, sha in receipt["scripts"].items():
        require(digest(HERE/file) == sha, f"driver drift {file}")
    for key, item in receipt["oracles"].items():
        require(item["sha256"] == receipt["inputs"][f"crates/falcon_512/src/fixtures/{key}.cairo"],
                "fixture digest")
        require(item["checked_roots"] == 512 and
                item["valid_norm"] <= 34034726 < item["wrong_message_norm"], "oracle mismatch")
    observed = {}
    for label, order in (("control","AAAA"),("one","ABBA"),("two","ABBA")):
        runs = receipt["runs"][label]
        require("".join(s["arm"] for s in runs) == order, "wrong order")
        for i, sample in enumerate(runs):
            filename = f"{label}-{i}-{sample['arm']}.log.gz"
            require(sample["file"] == filename, "wrong raw run")
            sha = sample["sha256"]
            require(re.fullmatch("[0-9a-f]{64}",sha), "digest grammar")
            raw = folder/filename
            if not raw.is_file():
                raw = HERE / "logs" / (sha+".gz")
            require(raw.is_file() and digest(raw) == sha, "trace digest mismatch")
            results = parse(raw, sha)
            require(observed.setdefault(sample["arm"], results) == results, "counter drift")
    classes = json.loads((folder/"classes.json").read_text())
    require(classes.keys() == observed.keys(), "missing class arm")
    for k in observed:
        require(classes[k].keys() == VARIANTS.keys(), "missing account")
        for name, record in classes[k].items():
            for field in ("path","abi_sha256","selectors"):
                require(record[field] == classes["A"][name][field], "account boundary changed")
            for field in ("class_hash","compiled_class_hash","legacy_compiled_class_hash"):
                require(0 < int(record[field], 16) < 2**251+17*2**192+1, "malformed class hash")
    diff = json.loads((folder/"differential.json").read_text())
    require(diff["perseverance"] == PIN and diff["jezero"] == JEZERO, "bad signer fixture pin")
    require(diff["fixture"] == "007e56a25a08bebc94bca103cb256c4a482bbf30e8bcc7d94763797a587bf7a3",
            "signer inputs changed")
    require(diff["inputs"].keys() == receipt["inputs"].keys(), "missing differential inputs")
    changed = {k for k,v in diff["inputs"].items() if receipt["inputs"][k] != v}
    require(changed == {"probe/lib.cairo", "test/cairo_project.toml"}, "verifier drift")
    require(len(diff["runs"]) == 2, "missing differential run")
    require(set(diff["norms"]) == {"direct", "hint"}, "missing signer vector")
    for row in diff["norms"].values():
        require(row["valid"] <= 34034726 < row["wrong_hash"], "signer decision")
    for arm, row in zip(("A","B"),diff["runs"]):
        require(row["compiler"] == receipt["tools"][arm], "differential compiler drift")
        names = [s[0] for s in COST.findall(row["log"])]
        expected = {f"probe::{op}_{mode}" for mode in ("hint","direct")
                    for op in ("transaction","coefficients")}
        require(len(names)==4 and set(names)==expected and
                "test result: ok. 4 passed; 0 failed; 0 ignored;" in row["log"],
                "incomplete differential coverage")
    return observed


def store(capture, classes, differential, dest):
    """Byte-identical gzipped raw logs are stored once under their digest."""
    dest.mkdir(exist_ok=False)
    manifest = capture/"capture.json"
    logs = HERE/"logs"
    logs.mkdir(exist_ok=True)
    for group in json.loads(manifest.read_text())["runs"].values():
        for sample in group:
            source = capture/sample["file"]
            sha = digest(source)
            require(sha == sample["sha256"], "bad raw trace")
            output = logs/(sha+".gz")
            if not output.exists():
                output.write_bytes(source.read_bytes())
            require(source.read_bytes() == output.read_bytes(), "bad duplicate")
    (dest/"capture.json").write_bytes(manifest.read_bytes())
    (dest/"classes.json").write_bytes(classes.read_bytes())
    (dest/"differential.json").write_bytes(differential.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, nargs="?", default=HERE/"integrated")
    parser.add_argument("--store", nargs=3, type=Path, metavar=("CAPTURE", "CLASSES", "DIFFERENTIAL"))
    args = parser.parse_args()
    if args.store:
        store(*args.store, args.folder)
    results = review(args.folder)
    for name in sorted(results["A"]):
        if name.startswith("reject_"):
            continue
        print(name)
        for k, arm in results.items():
            r = arm[name]
            p = r.get("profile", {})
            print(k, r["steps"], r["gas"], r["builtins"].get("range_check_builtin",0),
                  r["holes"], p.get("ntt"), p.get("hash_to_point"))
