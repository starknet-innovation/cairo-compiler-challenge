"""Recheck scope, proof, pinned small-divisor schedule, tables and resource receipts."""
import ast
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from controls import RADICES, cases, generate
from measure_codec import HERE, BT, PATCH, PINS, PIN, project, digest, check
from measure import diff


def verify_projections(original, source):
    """Generate the projection rows from the original path layout and compare every entry."""
    def table(text, symbol):
        return ast.literal_eval(text.split("const "+symbol+":")[1].split("= ", 1)[1].split(";")[0])

    slots = table(original, 'PATH_SLOTS')
    actual = table(source, 'PROJECTIONS')
    check(slots == table(source, 'PATH_SLOTS') and len(slots) == len(actual) == 144, "path widths")
    for index, slot in enumerate(slots):
        offset, matched = divmod(slot, 32)
        group, shift = divmod(15960 + offset, 248)
        lane = 2*group
        if shift >= 120:
            lane += 1
            shift -= 120
        width = 128 if lane % 2 else 120
        first = min(120 - matched, width - shift)
        second = 120 - matched - first
        check(0 <= second <= 120 and 0 <= shift < width and 0 <= lane <= 161, "slot bounds")
        expected = (lane, 2**shift, 2**first - 1, 2**second - 1, 2**matched,
                    2**(matched+first), 2**matched - 1)
        check(actual[index] == expected, f"slot {index}")


def schedule(source):
    """Recompute every mixed-radix batch and verify that dropped quotient limbs are always zero."""
    bound = 2**1272-1
    cursor = 0
    calls = []
    widths = []
    while cursor < len(RADICES):
        divisor = 1
        start = cursor
        while cursor < len(RADICES) and divisor * RADICES[cursor] < 2**64:
            divisor *= RADICES[cursor]
            cursor += 1
        check(start < cursor, "non-progressing schedule")
        width = (bound.bit_length() + 63)//64
        widths.append(width)
        if width == 1:
            check(cursor == 185 and f'if u0 >= {divisor} {{ return None; }}' in source, "last digit")
            break
        bound //= divisor
        check(bound < 2**(64*(width-1)), "leading quotient overflow")
        calls.extend((str(i), str(i), str(divisor)) for i in reversed(range(width-1)))
    check(widths == list(range(20,0,-1)), "wrong width schedule")
    pattern = r'let \(u(\d+), r\) = advance\(r, u(\d+), (\d+)\);'
    check(re.findall(pattern, source) == calls, "long division schedule")
    check(source.count("nine(ref digits, ") == 18 and 135**9 < 2**64, "last 162 digits")
    check(math.prod(RADICES) == 4070112301205913600*14182689261312000000*135**162, "radix")
    for count in (31,9):
        text = source.split(f"fn unpack{count}(")[1].split("\n}")[0]
        reads = re.findall(r'DivRem::div_rem\(w(\d+), (0x[0-9a-f]+)\);', text)
        carry = 0
        for i, (name, divisor) in enumerate(reads):
            check(int(name) == i and int(divisor,16) == 2**(120-carry), "lane split")
            carry += 8 * (i%2)
        check(len(reads) == min(count,30) and text.count("chains.append(") == count, "lane count")
        check(carry == (120 if count == 31 else 32), "last partial lane")


def review(jezero):
    d = json.loads((HERE/"cases.json").read_text())
    sizes = json.loads((HERE/"sizes.json").read_text())
    tests = json.loads((HERE/"controls.json").read_text())
    audit = json.loads((HERE.parent/"audit.json").read_text())
    check(d["revisions"] == PINS and d["jezero"] == PIN, "revisions")
    check(d["patch"] == digest(PATCH) and d["measure"] == digest(HERE/"measure_codec.py"), "source")
    check(d["audit"] == digest(HERE.parent/"audit.json") and d["drivers"] == audit["drivers"], "arm")
    with TemporaryDirectory() as tmp:
        source = Path(tmp)/"source"
        stock = Path(tmp)/"stock"
        check(project(jezero, stock, False) == d["inputs"], "input digests")
        check(project(jezero, source, True)["src/codec.cairo"] == d["codec"], "patch digest")
        initial = (stock/"src/codec.cairo").read_text()
        final = (source/"src/codec.cairo").read_text()
        verify_projections(initial, final)
        schedule(final)
        control = hashlib.sha256((final+generate(initial)).encode()).hexdigest()
        check(control == tests["source"] and tests["generated_inputs"] == len(list(cases())), "tests")
    results = d["results"]
    for arm in ("main", "stock"):
        check(results[arm] == audit["results"][arm], "baseline")
        controls = tests["tests"][arm]
        check(len(controls) == 30 and len([k for k in controls if "::codec_diff::" in k]) == 10,
              "control count")
    order = ["stock", "stock"]
    for a,b in (("stock", "patched"), ("main", "patched"), ("stock", "stock_patched")):
        order.extend([a,b,b,a]*2)
        for name, key, old, new in diff(results[a]["tests"], results[b]["tests"]):
            if new > old:
                print("increase", a, b, name, key, old, new)
    check(order == [s[0] for s in d["samples"]], "ABBA order")
    for label, pin in d["samples"]:
        check(hashlib.sha256(json.dumps(results[label], sort_keys=True).encode()).hexdigest() == pin,
              "counter drift")
    for label, info in results.items():
        check(all(info[k] == results["stock"][k] for k in ("abi", "entries")), "ABI")
        check(info["classes"]["compiled"] == sizes[label]["compiled_hash"], "class digest")
        for case, row in info["traces"].items():
            check(row["trace"] == results["stock"]["traces"][case]["trace"], "frames and answers")
        fn = info["traces"][BT]["functions"]
        codec = sum(v for k,v in fn.items() if "::codec::" in k)
        print(label, codec, info["traces"][BT]["counters"])
    lean = subprocess.check_output(["elan", "run", "leanprover/lean4:v4.36.0", "lean",
                                    "-DwarningAsError=true", "Codec.lean"], text=True, cwd=HERE)
    check("sorryAx" not in lean and lean.count("'WireCodec.") == 10, "Lean assumptions")
    print(lean, end="")


if __name__ == "__main__":
    review(Path(sys.argv[1]).resolve())
