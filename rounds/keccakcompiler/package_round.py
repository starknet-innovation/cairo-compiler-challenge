"""Package the public inputs and verified Sierra/CASM outputs for the node team."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from measure_round import HERE, PREVIOUS, check, digest, read
from review_round import review


def package(previous, exports, output):
    root = HERE / "measured"
    review(root)
    check(digest(previous) == "131ddf674a539114f0949c96b1e3cd9888f404538762a31efc523f4d71c93c5f",
          "wrong metered archive")
    ref = read(PREVIOUS / "classes.json")
    profiles = dict(stock=ref["stock"], default=ref["default"],
                    shared=read(root / "classes.json")["classes"])
    data = {"README.md": (HERE/"NODE.md").read_bytes(),
            "classes.json": (json.dumps(profiles,sort_keys=True,indent=2)+"\n").encode()}
    with ZipFile(previous) as z:
        for source in ("LICENSE", "shake.cairo", "blake.cairo"):
            data[source] = z.read(source)
        for name,variants in profiles.items():
            for variant,meta in variants.items():
                for suffix, key in (("contract_class","sierra_sha256"),
                                    ("compiled_contract_class","casm_sha256")):
                    file = f"{variant}.{suffix}.json"
                    path = f"{name}/{file}"
                    buf = ((exports/variant/file).read_bytes() if name=="shared" else z.read(path))
                    check(sha256(buf).hexdigest()==meta[key], path)
                    data[path] = buf
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in (".gz",".json"):
            data["evidence/"+str(p.relative_to(root))] = p.read_bytes()
    data["SHA256SUMS"] = "".join(f"{sha256(buf).hexdigest()}  {path}\n"
                                  for path,buf in sorted(data.items())).encode()
    with ZipFile(output, "x") as z:
        for path,buf in sorted(data.items()):
            info = ZipInfo(path)
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            z.writestr(info, buf, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(output) as z:
        check(set(z.namelist())==set(data) and all(z.read(k)==v for k,v in data.items()),
              "wrong archive")
    print(digest(output))


if __name__ == "__main__":
    package(*(Path(x).resolve() for x in sys.argv[1:]))
