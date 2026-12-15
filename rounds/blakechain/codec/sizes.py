"""Recapture artifact word counts against the recorded class files."""
from pathlib import Path
import argparse
import json
import subprocess
from tempfile import TemporaryDirectory

from measure_codec import HERE, check, digest, project


def sizes(jezero, drivers, tmp):
    data = json.loads((HERE / "cases.json").read_text())
    result = {}
    for label, arm in data["tools"].items():
        tree = drivers.parent.parent / ("chainstock" if arm == "stock" else "chaincompiler")
        dest = tmp / label
        project(jezero, dest, "patched" in label)
        program = drivers / arm / "export"
        check(digest(program) == data["drivers"][arm]["export"], "unrecognized exporter")
        info = json.loads(subprocess.check_output([
            program, "blake2s", dest, dest / "sierra.json", dest / "casm.json"
        ], cwd=tree))
        for name, pin in data["results"][label]["files"].items():
            check(digest(dest / name) == pin, "class file drift")
        result[label] = {key: info[key] for key in ("bytecode", "sierra", "compiled_hash")}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("jezero", "drivers", "dest"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        result = sizes(args.jezero.resolve(), args.drivers.resolve(), Path(tmp))
    with args.dest.open("x") as out:
        json.dump(result, out, indent=2, sort_keys=True)
        out.write("\n")
