"""Create a deterministic node handoff without changing compiler inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from workload import PIN, ROOT, VARIANTS, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("perseverance", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("inputs", nargs="+", help="receipt_dir=export_dir/classes")
    args = parser.parse_args()
    data = {}
    records = {}
    for pair in args.inputs:
        receipt, tree = map(Path, pair.split("=",1))
        capture = json.loads((receipt/"capture.json").read_text())
        classes = json.loads((receipt/"classes.json").read_text())
        if capture["perseverance"] != PIN:
            raise ValueError("unexpected source pin")
        for arm in ("A", "B"):
            commit = capture["tools"][arm]["commit"]
            if records.setdefault(commit,classes[arm]) != classes[arm]:
                raise ValueError("nonidentical repeated class")
            for name in VARIANTS:
                for suffix, field in (("contract_class","sierra_sha256"),
                                      ("compiled_contract_class","casm_sha256")):
                    file = f"{name}.{suffix}.json"
                    buf = (tree/arm/name/file).read_bytes()
                    if sha256(buf).hexdigest() != classes[arm][name][field]:
                        raise ValueError(f"class mismatch {arm}/{name}/{field}")
                    data[f"{commit}/{file}"] = buf
    data["classes.json"] = (json.dumps(records, sort_keys=True, indent=2)+"\n").encode()
    files = ["LICENSE", "crates/falcon_512/src/fixtures/shake.cairo",
             "crates/falcon_512/src/fixtures/blake.cairo"]
    for file in files:
        data[Path(file).name] = run("git", "show", PIN+":"+ROOT+"/"+file, cwd=args.perseverance)
    data["README.txt"] = f"""Falcon-512 research account classes
Source https://github.com/starknet-innovation/perseverance/tree/{PIN}/{ROOT}
Each directory is named by the Cairo compiler revision. See classes.json
for Sierra and compiled class hashes, selector lists and file SHA-256 digests.
The *.contract_class.json files are Sierra, with *.compiled_contract_class.json
holding their corresponding CASM. Check node support for Sierra 1.10 before use.
These classes and test vectors are experimental and unaudited.
Use shake.cairo for SHAKE-256 and blake.cairo for the counter-mode BLAKE2s
profile. Constructor input is the serialized key array (length 29 and 29 words).
Direct accounts take the first 31 signature words. Hint accounts take all 60.
The supplied signatures authenticate only the benchmark message. A live transaction
needs a matching signature over the transaction hash.
""".encode()
    with ZipFile(args.output, "x") as z:
        for name, payload in sorted(data.items()):
            info=ZipInfo(name)
            info.external_attr=0o100644 << 16
            info.create_system=3
            z.writestr(info, payload, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(args.output) as z:
        if set(z.namelist()) != set(data) or any(z.read(k) != v for k,v in data.items()):
            raise ValueError("package mismatch")
    print(args.output, len(records), sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
