"""Inspect compiled Sierra and retain all four hash tuples and ABI digests."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from measure_round import PREVIOUS, check, digest, identity, read, run, save
sys.path.insert(0, str(PREVIOUS.parents[1] / "falcon512"))
from classes import build
from check_classes import check as crosscheck


def loop(extract, cls):
    """Inspect the unique Keccak round in compiled Sierra without function names."""
    program = json.loads(run([extract, cls], cls.parent))
    lib = {d["id"]["id"]:d["long_id"] for d in program["libfunc_declarations"]}
    ty = {d["id"]["id"]:d["long_id"] for d in program["type_declarations"]}
    points = [f["entry_point"] for f in program["funcs"]] + [len(program["statements"])]
    regions = []
    for start, stop in zip(points, points[1:]):
        body = program["statements"][start:stop]
        names = [lib[s["Invocation"]["libfunc_id"]["id"]]["generic_id"]
                 if "Invocation" in s else "return" for s in body]
        if names.count("bitwise") == 101 and names.count("u128_overflowing_sub") == 25:
            regions.append((start,body,names))
    (start, body, names), = regions
    for name in ("felt252_mul", "u128s_from_felt252", "bounded_int_div_rem", "bounded_int_add"):
        check(names.count(name) == 29, "changed rotation checks")
    aliases, stores, subtracts = set(), [], []
    for index,(name,stmt) in enumerate(zip(names, body)):
        if name == "return":
            continue
        invocation = stmt["Invocation"]
        args = [a["id"] for a in invocation["args"]]
        results = [r["id"] for r in invocation["branches"][0]["results"]]
        if name == "const_as_immediate":
            k, = lib[invocation["libfunc_id"]["id"]]["generic_args"]
            const = ty[k["Type"]["id"]]
            if const["generic_id"] == "Const" and const["generic_args"][1:] == [
                    {"Value":[1, [2**32-1,2**32-1]]}]:
                check(ty[const["generic_args"][0]["Type"]["id"]]["generic_id"] == "u128",
                      "wrong mask type")
                check(not aliases, "multiple masks")
                aliases.update(results)
        if name == "dup" and args[0] in aliases:
            aliases.update(results)
        if name == "store_temp" and args[0] in aliases:
            check(results == args, "mask renamed")
            stores.append(index)
        if name == "u128_overflowing_sub":
            check(args[1] in aliases and len(invocation["branches"]) == 2, "wrong subtraction")
            subtracts.append(args[1])
    check(len(aliases) == 25 and set(subtracts) == aliases, "unexpected fan-out")
    # Canonicalize all remaining operations, operands, results and edge
    # destinations to compare the two control-flow graphs modulo mask stores.
    ranks = {i+start:i-sum(j < i for j in stores) for i in range(len(names))}
    code = []
    for i,(name,stmt) in enumerate(zip(names,body)):
        if i in stores:
            continue
        if name == "return":
            code.append(stmt)
            continue
        inv = stmt["Invocation"]
        for branch in inv["branches"]:
            if branch["target"] != "Fallthrough":
                branch["target"] = ranks[branch["target"]["Statement"]]
        code.append([name, inv["args"], inv["branches"]])
    normalized = sha256(json.dumps(code,sort_keys=True).encode()).hexdigest()
    return dict(ops=dict(Counter(names)), mask_stores=stores, normalized_sha256=normalized)


def main(a, b, src, jezero, previous_classes, rust, extract, out):
    tools = identity(a,b,src)
    reference = read(PREVIOUS / "classes.json")["default"]
    result = dict(tools=tools, rust_checker=digest(rust), extractor=digest(extract), loops={})
    for name, base in reference.items():
        print(name, flush=True)
        directory = out / "classes/B" / name
        row = build(b,src,directory,jezero,name)
        check(all(row[key]==base[key] for key in ("path","abi_sha256","selectors")), "ABI changed")
        save(row, out / f"B-{name}.json")
        if name.startswith("shake"):
            file = f"{name}.contract_class.json"
            before = previous_classes / name / file
            check(digest(before) == base["sierra_sha256"], "wrong reference")
            result["loops"][name] = [loop(extract, before),loop(extract, directory/file)]
    result["classes"] = crosscheck("B",out,rust)
    check(identity(a,b,src)==tools,"compiler changed")
    save(result, out/"classes.json")


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:]))
