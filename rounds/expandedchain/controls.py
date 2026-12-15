"""Cairo descriptor controls, independently computed outputs and exact panic payloads."""
from dataclasses import replace
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from run import B, HERE, check, digest, prepare
from measure import parse

sys.path.insert(0, str(B / "assurance"))
from verify import boundaries, update
from checked import relation


def expression(call):
    descriptor = ", ".join(map(str,call.descriptor))
    rows = ", ".join("["+", ".join(map(str, row))+"]" for row in call.rows)
    return f"super::blake2s_chain(BoxTrait::new([{descriptor}]), @array![{rows}]).unbox()"


def controls():
    cases = boundaries()
    guard, single, even, odd = cases
    good = list(cases)
    for c in cases:
        stop = c.descriptor[5]
        good.append(replace(c, descriptor=update(c.descriptor,4,stop)))
        good.append(replace(c, descriptor=update(c.descriptor,4,stop-1)))
    good.append(replace(guard, descriptor=update(guard.descriptor,5,1)))
    bad = []
    for c, i, value, code in (
        (guard,0,guard.descriptor[0]+1,"HEADER"), (guard,1,2,"HEADER"),
        (guard,11,2,"HEADER"), (guard,4,20,"RANGE"), (single,5,54,"RANGE"),
        (guard,0,3*256+15*4096,"GUARD"), (guard,0,3*256+4*2**28,"GUARD"),
        (guard,5,20,"GUARD"), (guard,6,1,"GUARD"), (single,0,256,"WOTS"),
        (single,0,4*4096,"WOTS"), (even,0,5*2**28,"WOTS"), (odd,5,43,"LIMIT"),
        (single,6,9,"PAIRS"), (even,6,0,"PAIRS"), (odd,6,9,"PAIRS"),
    ):
        bad.append((replace(c,descriptor=update(c.descriptor,i,value)),code))
    bad.append((replace(even,rows=even.rows[:-1]),"LENGTH"))
    bad.append((replace(odd,rows=odd.rows+(odd.rows[0],)),"LENGTH"))
    for idx in (4,9):
        broken = update(even.rows,8,update(even.rows[8],idx,2))
        for length in (0,1):
            bad.append((replace(even, descriptor=update(even.descriptor,5,length), rows=broken),"ROW"))
    source = ["#[cfg(test)]", "mod chain_controls {"]
    for i, call in enumerate(good):
        expected = ", ".join(map(str, relation(call).output))
        source.append(f"#[test]\nfn valid_{i}() {{ assert_eq!({expression(call)}, [{expected}]); }}")
    for i, (call, code) in enumerate(bad):
        source.append(f"#[test]\n#[should_panic(expected: ('CHAIN_{code}',))]\n"
                      f"fn invalid_{i}_{code.lower()}() {{ let _ = {expression(call)}; }}")
    source.append("}")
    return "\n".join(source), len(good), len(bad)


def run(root, tmp):
    source = tmp/"src"
    prepare(root/"paired", source)
    test_source, accepted, rejected = controls()
    with (source/"src/hash/blake2s.cairo").open("a") as f:
        f.write("\n"+test_source+"\n")
    args = [root/"main"/"observe", "blake2s", source, "--starknet", "", tmp]
    text = subprocess.check_output(args, cwd=root.parent.parent/"chaincompiler", text=True)
    tests = parse(text, 20+accepted+rejected)
    return dict(accepted=accepted, rejected=rejected, source=digest(source/"src/hash/blake2s.cairo"),
                tests={k:v for k,v in tests.items() if 'chain_controls::' in k})


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        record = run(Path(sys.argv[1]).resolve(), Path(tmp))
    with Path(sys.argv[2]).open("x") as out:
        json.dump(record, out, sort_keys=True, indent=2)
        out.write("\n")
    print(record["accepted"], record["rejected"])
