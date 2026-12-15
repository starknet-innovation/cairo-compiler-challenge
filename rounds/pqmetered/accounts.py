"""Export account Sierra/CASM for both modes and verify an archived stock control."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile

from matrix import BASE, HERE, MODES, STOCK, check, digest, identity, read, run, save
from check_classes import check as crosscheck


def main(stock, tree, tools, src, jezero, stock_zip, rust_checker, dest):
    initial = identity(stock, tree, tools, src)
    release = tree / "target/release/starknet-sierra-compile"
    sdk = jezero / "bindings/ts/node_modules/starknet"
    stock_meta = read(BASE / "classes.json")["A"]
    src_hash = digest(rust_checker)
    result = {}
    for mode in MODES:
        for name, ref in stock_meta.items():
            print(mode, name, flush=True)
            out = dest / "classes" / mode / name
            out.mkdir(parents=True)
            si = out / f"{name}.contract_class.json"
            ca = out / f"{name}.compiled_contract_class.json"
            if mode == "stock":
                with ZipFile(stock_zip) as archive:
                    for item in (si, ca):
                        item.write_bytes(archive.read(f"{STOCK}/{item.name}"))
                check(digest(si) == ref["sierra_sha256"] and digest(ca) == ref["casm_sha256"],
                      "archived class changed")
            else:
                run([tools / "export", mode, src / "account", ref["path"], si], tree)
                run([release, si, ca], tree)
            s, c = read(si), read(ca)
            hashes = json.loads(run(["node", BASE.parent / "classes.cjs", sdk, si, ca], tree))
            row = dict(path=ref["path"], sierra_words=len(s["sierra_program"]),
                       casm_words=len(c["bytecode"]), sierra_sha256=digest(si), casm_sha256=digest(ca),
                       abi_sha256=sha256(json.dumps(s["abi"], sort_keys=True).encode()).hexdigest(),
                       selectors={k:[x["selector"] for x in v] for k,v in s["entry_points_by_type"].items()},
                       **hashes)
            check(all(row[k] == ref[k] for k in ("abi_sha256", "selectors")), "interface changed")
            check(mode != "stock" or row == ref, "stock metadata mismatch")
            save(row, dest / f"{mode}-{name}.json")
        result[mode] = crosscheck(mode, dest, rust_checker)
    check(identity(stock, tree, tools, src) == initial and digest(rust_checker) == src_hash,
          "inputs changed during export")
    save(dict(compilers=initial, rust_checker=src_hash,
              scripts={p.name:digest(p) for p in [HERE / "accounts.py", BASE.parent / "classes.cjs",
                       BASE.parent / "check_classes.py", BASE.parent / "hashes.rs"]}),
         dest / "export.json")
    save(result, dest / "classes.json")


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:]))
