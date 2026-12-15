"""Emit deployable classes for a paired challenge receipt. Never overwrite a prior package."""
import argparse
import json
from pathlib import Path

from classes import build
from capture import identity, digest
from check_classes import linker, check
from workload import VARIANTS


def main():
    parser=argparse.ArgumentParser()
    for name in ("capture","stock","candidate","jezero","output"):
        parser.add_argument(name, type=Path)
    args=parser.parse_args()
    src=(args.capture/"source").resolve()
    manifest=json.loads((args.capture/"capture.json").read_text())
    if manifest["inputs"] != {str(p.relative_to(src)):digest(p) for p in src.rglob("*") if p.is_file()}:
        raise ValueError("Test and class source differ")
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    linker(args.stock.resolve(), out/"hashes")
    results={}
    for arm,compiler in (("A",args.stock.resolve()),("B",args.candidate.resolve())):
        if identity(compiler)!=manifest["tools"][arm]:
            raise ValueError("Release mismatch")
        for scheme in VARIANTS:
            print(arm, scheme,flush=True)
            hashes=build(compiler, src, out/"classes"/arm/scheme, args.jezero.resolve(), scheme)
            (out/f"{arm}-{scheme}.json").write_text(json.dumps(hashes,indent=2)+"\n")
        if identity(compiler)!=manifest["tools"][arm]:
            raise ValueError("Release changed")
        results[arm]=check(arm,out,out/"hashes")
    for scheme in VARIANTS:
        for item in ("abi_sha256","selectors"):
            if results["A"][scheme][item]!=results["B"][scheme][item]:
                raise ValueError("Changed account interface")
    (out/"classes.json").write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    main()
