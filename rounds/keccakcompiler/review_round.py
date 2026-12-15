"""Read-only comparison of exact resource, signer and emitted Sierra receipts."""
import gzip
from pathlib import Path
import subprocess
import sys

from measure_round import HERE, MERGE, PREVIOUS, check, digest, probes, read
from measure import parse
from verify import signer_rows


def attribution(raw):
    by_test = {}
    for section in raw.split("test probe::")[1:]:
        name = section.split()[0]
        if name.startswith("full_"):
            by_test[name] = sum(int(line.rsplit(" ",1)[1]) for line in section.splitlines()
                                if "::shake256::keccak_f1600" in line)
    return by_test


def review(root):
    seal = read(HERE / "commit.json")
    check(seal["base"] == MERGE and seal["patch"] == digest(HERE / "share.patch"), "patch")
    for name, key in seal["files"].items():
        if name in ("classes.json", "capture.json"):
            # A fresh replay may have different driver fingerprints.
            if root.resolve() != (HERE / "measured").resolve():
                continue
            path = root / name
        else:
            path = HERE / name
        check(digest(path) == key, f"changed evidence {name}")
    cap = read(root / "capture.json")
    check(cap["base"]==MERGE and cap["patch"]==digest(HERE/"share.patch"), "compiler")
    check(cap["inputs"]==read(PREVIOUS/"matrix.json")["inputs"], "project")
    check(all(digest(HERE/name)==v for name,v in cap["scripts"].items()), "scripts")
    check("".join(a for a,_ in cap["runs"])=="ABBAABBA","order")
    samples = {}
    for arm,key in cap["runs"]:
        path = root / "logs" / (key + ".gz")
        check(digest(path) == key, "altered raw log")
        raw = gzip.decompress(path.read_bytes()).decode()
        sample = probes(raw), attribution(raw)
        check(sample == samples.setdefault(arm, sample), "unstable VM counters")
    a,b = samples["A"][0],samples["B"][0]
    prior = read(PREVIOUS / "matrix.json")["runs"][0][1]
    path = PREVIOUS / "logs" / (prior["sha256"] + ".gz")
    check(digest(path) == prior["sha256"] and prior["mode"] == "default", "wrong reference")
    check(a == probes(gzip.decompress(path.read_bytes()).decode()), "baseline counters differ")
    check(a.keys()==b.keys(), "different tests")
    changed = [n for n in a if a[n]!=b[n]]
    check(len(changed)==11 and all("_shake_" in n for n in changed), "unexpected changed set")
    for name in changed:
        check(a[name]==(b[name][0]+518400,b[name][1]+5184,*b[name][2:]), "unexpected delta")
    for arm,expected in [("A",154818),("B",149634)]:
        check(samples[arm][1]=={f"full_{h}_{m}":expected if h=="shake" else 0
                                for h in ("shake","blake") for m in ("direct","hint")}, "scope")
    for name in sorted(a):
        if name.startswith(("probe::full_","probe::account_")):
            print(name, a[name][1], b[name][1], b[name][0], b[name][3]["range_check_builtin"],
                  b[name][2])
    old,new = [signer_rows(cap["signers"][i]) for i in ("A","B")]
    check(old == signer_rows(read(PREVIOUS / "signers.json")["logs"]["default"]), "signer pin")
    for name in old:
        check(old[name][2:] == new[name][2:] and int(new[name][1]) < int(old[name][1]),
              "signer outcomes")
    classes = read(root / "classes.json")
    check(classes["tools"]==cap["tools"], "different exporter")
    ref = read(PREVIOUS / "classes.json")["default"]
    check(classes["classes"] == read(HERE / "measured/classes.json")["classes"], "wrong classes")
    check(ref.keys() == classes["classes"].keys(), "missing variant")
    for name, base in ref.items():
        cls = classes["classes"][name]
        if name.startswith("blake"):
            check(cls == base, "BLAKE class changed")
            continue
        check(all(cls[k] == base[k] for k in ("abi_sha256","selectors","path")), "interface")
        x,y = classes["loops"][name]
        check(len(x["mask_stores"])==25 and len(y["mask_stores"])==1, "mask sharing")
        check(x["normalized_sha256"]==y["normalized_sha256"], "Sierra edges changed")
        before = x["ops"].copy()
        before["store_temp"] -= 24
        check(before == y["ops"], "Sierra instructions differ")
    guards = [parse((HERE / f"{k}-guard.log").read_text(),4) for k in ("before","after")]
    for label,expected in [("boundary",4),("first_exit",0),("second_exit",1),("final_exit",2)]:
        old,new = [g[f"guards::guards::{label}"] for g in guards]
        check(old["steps"]-new["steps"]==expected and
              old["builtin.range_check_builtin"]==new["builtin.range_check_builtin"], "guard")
    subprocess.run(["lean","-DwarningAsError=true","Materialize.lean"],cwd=HERE,check=True)
    print("Two ABBA sequences, 44 cases, signer probes, scoped counts, guards and class receipts agree")


if __name__ == "__main__":
    review(Path(sys.argv[1]) if len(sys.argv)>1 else HERE / "measured")
