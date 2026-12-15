"""Inject the independent Falcon transaction differential into the pinned project."""
from hashlib import sha256
from pathlib import Path
import shutil
import sys

from matrix import (BASE, MODES, PIN, ROOT, check, code, digest, identity, invoke,
                    manifest, read, run, save)


def main(stock, tree, tools, src, perseverance, dest):
    initial = identity(stock, tree, tools, src)
    out = dest / "src"
    shutil.copytree(src, out)
    path = str(Path(ROOT).parent / "snforge/tests/signers/vectors.cairo")
    fixture = run(["git", "show", PIN + ":" + path], perseverance)
    generated, norms = code(fixture.decode())
    (out / "probe/lib.cairo").write_text(generated)
    with (out / "test/cairo_project.toml").open("a") as file:
        file.write('[config.override.probe.dependencies.pqbench_ntt]\ndiscriminator = "pqbench_ntt"\n')
    archived = read(BASE / "differential.json")
    details = dict(path=path, fixture=sha256(fixture).hexdigest(), norms=norms, inputs=manifest(out))
    check(all(archived[k] == v for k,v in details.items()), "different signer oracle")
    logs = {}
    for mode in MODES:
        print("signer", mode, flush=True)
        raw = invoke(mode, stock, tree, tools, out).decode()
        check("test result: ok. 4 passed; 0 failed; 0 ignored;" in raw, "unexpected signer results")
        for test in ("transaction", "coefficients"):
            for kind in ("direct", "hint"):
                check(f"test probe::{test}_{kind} ... ok" in raw, "changed signer tests")
        logs[mode] = raw
    check(initial == identity(stock, tree, tools, src) and details["inputs"] == manifest(out),
          "changed source or tools")
    save(dict(**details, tools=initial["tools"], logs=logs, oracle=digest(BASE.parent / "differential.py")),
         dest / "signers.json")


if __name__ == "__main__":
    main(*(Path(x).resolve() for x in sys.argv[1:]))
