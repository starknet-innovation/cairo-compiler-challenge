"""Rebuild the handoff from the verified measurement and matching actual classes."""
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from matrix import HERE, PIN, ROOT, check, read, run
from verify import verify


def package(receipts, exports, repo, output):
    verify(receipts)
    classes = read(receipts / "classes.json")
    payload = {"README.md": (HERE / "HANDOFF.md").read_bytes()}
    for mode, variants in classes.items():
        for name, meta in variants.items():
            for suffix, sha in (("contract_class", "sierra_sha256"),
                                ("compiled_contract_class", "casm_sha256")):
                file = f"{name}.{suffix}.json"
                buf = (exports / "classes" / mode / name / file).read_bytes()
                check(sha256(buf).hexdigest() == meta[sha], f"class mismatch {mode}/{name}/{suffix}")
                payload[f"{mode}/{file}"] = buf
    for file in receipts.rglob("*"):
        if file.is_file() and file.suffix in (".gz", ".json"):
            payload[str(file.relative_to(receipts))] = file.read_bytes()
    for file in ("LICENSE", "crates/falcon_512/src/fixtures/shake.cairo",
                 "crates/falcon_512/src/fixtures/blake.cairo"):
        data = run(["git", "show", f"{PIN}:{ROOT}/{file}"], repo)
        if file != "LICENSE":
            check(sha256(data).hexdigest() == read(receipts / "matrix.json")["inputs"][file],
                  "fixture mismatch")
        payload[Path(file).name] = data
    payload["SHA256SUMS"] = "".join(f"{sha256(data).hexdigest()}  {name}\n"
                                    for name,data in sorted(payload.items())).encode()
    with ZipFile(output, "x") as z:
        for name, data in sorted(payload.items()):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(output) as z:
        check(len(payload) == len(z.namelist()) and all(z.read(k)==v for k,v in payload.items()),
              "package mismatch")
    print(output, sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    package(*(Path(x).resolve() for x in sys.argv[1:]))
