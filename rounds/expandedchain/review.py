"""Inspect local deterministic receipts without rebuilding classes."""
import subprocess

from run import HERE, B, NAMES, check, digest, diff, hashlib, json
from controls import controls

record = json.loads((HERE/"result.json").read_text())
tests = json.loads((HERE/"controls.json").read_text())
for root, field in [(B,"references"), (HERE,"sources")]:
    for path, pin in record[field].items():
        check(digest(root/path) == pin, path)
stock = json.loads((B/"audit.json").read_text())["results"]["stock"]
direct = json.loads((B/"portable.json").read_text())["results"]
expanded = record["results"]
control_text, ok, bad = controls()
check((tests["accepted"],tests["rejected"]) == (ok,bad) == (13,22), "controls")
check(len(tests["tests"]) == ok+bad, "test count")
check([x[0] for x in record["samples"]] == ["expanded","direct","direct","expanded"]*2,
      "sample order")
for arm, pin in record["samples"]:
    data = expanded if arm == "expanded" else direct
    check(hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest() == pin, arm)
for label, result in [("stock",stock), ("direct",direct), ("expanded",expanded)]:
    check(len(result["tests"]) == 20, "suite")
    check(all(result[k] == stock[k] for k in ("abi","entries")), "interface")
    for name in NAMES:
        row = result["traces"][name]
        check(row["native_finalize"] == sum(row["sites"].values()) == 2262, "opcodes")
        check(row["trace"] == stock["traces"][name]["trace"], "trace")
    print(label, result["classes"], result["traces"][NAMES[0]]["counters"])
    for k, counter, a, b in diff(result["tests"],expanded["tests"]):
        if b > a:
            print("increase",label,k,counter,a,b)
subprocess.run(["elan","run","leanprover/lean4:v4.36.0","lean","-DwarningAsError=true",
                "Chain.lean"], cwd=B/"assurance",check=True)
