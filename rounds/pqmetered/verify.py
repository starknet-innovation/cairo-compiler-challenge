"""Offline review of full Falcon matrix, class manifests and independent signer probes."""
import gzip
import json
from pathlib import Path
import sys
from matrix import (BASE, HERE, MERGE, MODES, ORDER, ROUNDS, STOCK, check, digest, probes,
                    read, reference, stock_reference)
from measure import COST

ISOLATED = ROUNDS / "nttblocks/measured"


def signer_rows(raw):
    check("test result: ok. 4 passed; 0 failed; 0 ignored;" in raw, "signer count")
    rows = {row[0]: row[1:] for row in COST.findall(raw)}
    check(set(rows) == {f"probe::{what}_{kind}" for what in ("coefficients", "transaction")
                        for kind in ("direct", "hint")}, "signer cases")
    return rows


def verify(root):
    cap = read(root / "matrix.json")
    check(cap["source_sha256"] == digest(HERE / "matrix.py"), "matrix changed")
    check(cap["stock"]["commit"] == STOCK and cap["candidate"]["commit"] == MERGE, "wrong pins")
    check(cap["inputs"] == read(BASE / "capture.json")["inputs"] ==
          read(ISOLATED / "capture.json")["inputs"], "fixture changed")
    check([[r["mode"] for r in group] for group in cap["runs"]] == ORDER, "order")
    rows = {}
    for group in cap["runs"]:
        for row in group:
            mode, sha = row["mode"], row["sha256"]
            path = root / "logs" / (sha + ".gz")
            check(digest(path) == sha, "wrong log")
            values = probes(gzip.decompress(path.read_bytes()).decode())
            check(rows.setdefault(mode, values) == values, "nondeterministic result")
    check(rows["stock"] == stock_reference(), "stock mismatch")
    check(rows["on"] == reference(ISOLATED), "isolated counters differ")
    divisor = reference(BASE)
    changed = []
    for mode in MODES:
        check(rows[mode].keys() == divisor.keys(), "different tests")
    for name, old in divisor.items():
        a, b, c = (rows[m][name] for m in MODES)
        check(a[4] == b[4] == c[4] == old[4], f"syscalls {name}")
        if old != b:
            changed.append(name)
            check((b[0]+1300800, b[1]+13008, *b[2:]) == old, f"block delta {name}")
            rc = c[3].copy()
            rc["range_check_builtin"] += 513
            check((c[0]+614910, c[1]+5790, c[2], rc, c[4]) == b, f"copy delta {name}")
        else:
            check(b == c, f"unexpected policy delta {name}")
    check(len(changed) == 10 and all("_direct" in name for name in changed), "unexpected hot set")
    aux = read(root / "signers.json")
    prior = read(BASE / "differential.json")
    check(aux["oracle"] == digest(BASE.parent / "differential.py") and
          all(aux[k] == prior[k] for k in ("path", "fixture", "inputs", "norms")), "signer vectors")
    check(aux["tools"] == cap["tools"] and set(aux["logs"]) == set(MODES), "signer builds")
    signed = {k:signer_rows(v) for k,v in aux["logs"].items()}
    for name, old in signed["default"].items():
        new = signed["on"][name]
        if name == "probe::transaction_direct":
            check((int(old[0])-int(new[0]), int(old[1])-int(new[1]), old[2]) ==
                  (1229820, 11580, new[2]), "changed direct signer")
        else:
            check(old == new, "unexpected signer change")
    check(signed["stock"] == signer_rows(prior["runs"][0]["log"]), "stock signer")
    check(signed["on"] == signer_rows(read(ISOLATED / "differential.json")["runs"][1]["log"]),
          "opt-in signer")
    # Pin the independently cross-checked manifest, including the new default
    # classes, so a substituted class hash cannot pass an ABI-only review.
    check(digest(root / "classes.json") ==
          "bf86ac93a386d6f41dffc5468fab9924af0c38e36b97a21b6ac26d5aca4d15a2",
          "unreviewed class manifest")
    classes = read(root / "classes.json")
    export = read(root / "export.json")
    check(export["compilers"] == {k:cap[k] for k in ("stock", "candidate", "inputs", "tools")},
          "uncoupled builds")
    check(export["scripts"]["accounts.py"] == digest(HERE / "accounts.py"), "export script")
    check(classes["stock"] == read(BASE / "classes.json")["A"], "stock class")
    check(classes["on"] == read(ISOLATED / "classes.json")["B"], "opt-in class")
    check(set(classes) == set(MODES) and classes["stock"].keys() == classes["default"].keys(),
          "missing classes")
    for name, ref in classes["stock"].items():
        for mode in MODES:
            new = classes[mode][name]
            check(all(ref[key] == new[key] for key in ("selectors", "abi_sha256", "path")),
                  f"interface {mode} {name}")
    for name in sorted(k for k in divisor if "::full_" in k or "::account_" in k):
        print(name)
        for label, data in [("stock", rows["stock"]), ("divisor", divisor),
                            ("default", rows["default"]), ("on", rows["on"])]:
            gas, steps, holes, builtins, _ = data[name]
            print(" ", label, steps, gas, builtins["range_check_builtin"], holes)
    print("Verified 704 cases, 12 signer tests, policy deltas and 12 class manifests")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else HERE / "measured")
