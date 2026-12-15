"""Build a portable source in a fresh directory and verify every retired frame."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
B = HERE.parent / "blakechain"
sys.path.insert(0, str(B))
from audit import NAMES, check, digest, host, inspect
from measure import diff


def prepare(src, dest):
    pinned = json.loads((B / "frames/paired.json").read_text())["inputs"]
    check(manifest(src) == pinned, "paired input drift")
    shutil.copytree(src, dest)
    file = dest / "src/hash/blake2s.cairo"
    original = file.read_text()
    a = original.index("// Experimental target boundary.")
    b = original.index("pub(crate) fn pair_words", a)
    file.write_text(original[:a] + (HERE / "expanded.cairo").read_text() + "\n" + original[b:])


def manifest(path):
    return {str(p.relative_to(path)): digest(p) for p in path.rglob("*") if p.is_file()}


def run(jezero, root, dest, tmp):
    src = tmp / "expanded"
    prepare(root / "paired", src)
    audit = json.loads((B / "audit.json").read_text())
    portable = json.loads((B / "portable.json").read_text())
    stock = audit["results"]["stock"]
    main = root.parent.parent / "chaincompiler"
    out = tmp / "out"
    out.mkdir()
    for tool in ["observe", "export"]:
        check(digest(root / "main" / tool) == audit["drivers"]["main"][tool], "driver")
        (out / tool).symlink_to(root / "main" / tool)
    from portable import prepare as direct
    direct(root / "source", tmp / "direct")
    check(manifest(tmp / "direct") == portable["inputs"], "direct inputs")
    samples, results = [], {}
    for arm in ["expanded", "direct", "direct", "expanded"] * 2:
        data = inspect(out, src if arm == "expanded" else tmp / "direct", jezero, main)
        check(results.setdefault(arm, data) == data, "repeated observation changed")
        check(all(data[k] == stock[k] for k in ("abi", "entries")), "interface")
        if arm == "direct":
            check(data == portable["results"], "direct baseline drift")
        for case in NAMES:
            check(data["traces"][case]["trace"] == stock["traces"][case]["trace"], "trace")
        h = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        samples.append([arm,h])
        print(arm, data["traces"][NAMES[0]]["counters"], flush=True)
    new = results["expanded"]
    record = dict(machine=host(), results=new, samples=samples, inputs=manifest(src),
                  sizes={k:v for k,v in json.loads((out / "class.json").read_text()).items()
                         if k in ("sierra", "bytecode")},
                  sources={p:digest(HERE/p) for p in ["run.py", "expanded.cairo"]},
                  references={p:digest(B/p) for p in ["audit.json", "portable.json", "frames/paired.json",
                              "SPEC.md", "assurance/Chain.lean", "audit.py", "assurance/oracle.bin.gz"]})
    for label, old in (("stock", stock), ("direct", results["direct"])):
        increases = [entry for entry in diff(old["tests"], new["tests"]) if entry[2]<entry[3]]
        print(label, len(increases), "counter increases")
    with dest.open("x") as f:
        json.dump(record, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("jezero", "opcode", "dest"):
        parser.add_argument(key, type=Path)
    a = parser.parse_args()
    with TemporaryDirectory() as tmp:
        run(a.jezero.resolve(), a.opcode.resolve(), a.dest, Path(tmp))
