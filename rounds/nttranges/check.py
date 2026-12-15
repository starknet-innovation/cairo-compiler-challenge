"""Instantiate Bounds.lean on the pinned verifier and replay VM divmod witnesses."""
import argparse
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
FALCON = HERE.parent / "falcon512"
sys.path.insert(0, str(FALCON))
import oracle
from workload import PIN, ROOT

Q, N, P = 12289, 512, 2**251 + 17 * 2**192 + 1
SHIFT = 2305326338167692580222332728864932068
MODES = ("shake", "blake")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pinned(file, content, expected):
    require(sha256(content).hexdigest() == expected, "changed source " + file)
    return content.decode()


def sources(checkout):
    capture = json.loads((FALCON / "ntt/capture.json").read_bytes())
    require(PIN == capture["perseverance"], "wrong source revision")
    for script in ("oracle.py", "workload.py"):
        pinned(script, (FALCON / script).read_bytes(), capture["scripts"][script])
    result = {}
    for path, digest in capture["inputs"].items():
        if path.startswith(("crates/ntt/", "crates/falcon_512/")):
            data = subprocess.check_output(["git", "show", f"{PIN}:{ROOT}/{path}"], cwd=checkout)
            result[path.split("/src/")[1]] = pinned(path, data, digest)
    packing = result["packing.cairo"]
    for digits in range(2, 10):
        require(f"type Acc{digits-1} = BoundedInt<0, {Q**digits-1}>;" in packing,
                "decoder admits noncanonical digits")
    return result


def tables(src):
    def levels(name):
        arrays = re.findall(r"; (\d+)\] = \[([^\]]+)\]", src[name + ".cairo"])
        return {int(h): list(map(int, re.findall(r"\d+", body))) for h, body in arrays}

    forward = levels("roots_felt")
    inverse = levels("roots_scaled")
    perm = levels("bitrev")[512]
    require(perm == [int(f"{i:09b}"[::-1], 2) for i in range(N)], "wrong bit reversal")
    roots = [Q - 1]
    for k in range(9):
        h = 1 << k
        w, t = forward[h], inverse[h]
        require(len(w) == len(t) == h, "missing twiddle")
        require(all(0 < a < Q and 0 < b < Q and 2*a*b % Q == 1
                    for a, b in zip(w, t)), "bad inverse twiddle")
        require([a*a % Q for a in w] == roots, "bad square root")
        roots = [v for a in w for v in (a, Q-a)]
    require(roots == oracle.roots(), "non-interoperable roots")
    return forward, inverse, perm


@dataclass(frozen=True)
class Word:
    """An inclusive interval plus one concrete Cairo field word."""
    low: int
    high: int
    value: int

    def __add__(self, other):
        return Word(self.low + other.low, self.high + other.high, (self.value + other.value) % P)

    def __sub__(self, other):
        return Word(self.low - other.high, self.high - other.low, (self.value - other.value) % P)

    def scale(self, w):
        require(w >= 0, "negative scale")
        return Word(self.low * w, self.high * w, self.value * w % P)

    def within(self, bound):
        require(0 <= self.low <= self.value <= self.high < bound <= P, "range failure")


def canonical(x):
    require(0 <= x < Q, "noncanonical coefficient")
    return Word(0, Q-1, x)


def reduce(words):
    for word in words:
        word.within(2**128)
    return [canonical(x.value % Q) for x in words]


def fast(src, tables, poly):
    """Check each unrolled SSA definition against the radix-2 signed graph."""
    forward, _, perm = tables
    require(f"const SHIFT: felt252 = {SHIFT};" in src and SHIFT % Q == 0, "wrong shift")
    ops = re.findall(r"let (v\d+) = ([fv]\d+) (.) ([fv]?\d+);", src)
    require(len(ops) == 6912, "missing forward operations")
    # Map the source DAG to the stagewise DAG by operand identity. This checks
    # the order of inputs, both sign branches, the twiddle and disjoint support.
    nodes, seen = {}, {f"f{i}" for i in range(N)}
    for dest, a, op, b in ops:
        key = a, op, b
        require(a in seen and (b.isdigit() or b in seen) and key not in nodes
                and dest not in seen, "malformed forward DAG")
        nodes[key] = dest
        seen.add(dest)
    stage = [(f"f{i}", canonical(poly[i]), (), 1 << i) for i in perm]
    for k in range(9):
        h, nxt = 1 << k, []
        for base in range(0, N, 2*h):
            for i, w in enumerate(forward[h]):
                a, x, path, mask = stage[base+i]
                b, y, twin, other = stage[base+h+i]
                require(path == twin and mask & other == 0, "invalid graph support")
                t = nodes.pop((b, "*", str(w)))
                for sign, z in [("+", x + y.scale(w)), ("-", x - y.scale(w))]:
                    name = nodes.pop((a, sign, t))
                    nxt.append((name, z, ((sign == "-", w),) + path, mask | other))
        stage = nxt
    require(not nodes, "unused forward definitions")
    shifted, paths = [], []
    for i, (name, x, path, mask) in enumerate(stage):
        require(mask == (1 << N) - 1, "incomplete support")
        require(f"let r{i}_bounded: U128AsBounded = upcast(felt252_as_u128({name} + SHIFT));"
                in src, "wrong reduction input")
        z = x + Word(SHIFT, SHIFT, SHIFT)
        z.within(2**122)
        shifted.append(z)
        paths.append(path)
    require([x.value % Q for x in shifted] == list(oracle.evaluate(poly)), "wrong evaluation")
    return shifted, paths


def layout(h, inv):
    """Yield blocks in append order, including the scalar or buffered odd half."""
    chunk = (4 if inv else 8) if h >= 8 else 1
    require(h % chunk == 0 and N % (2*h) == 0, "bad chunk")
    for base in range(0, N, 2*h):
        block = []
        for j in range(0, h, chunk):
            for i in range(j, j + chunk):
                pair = base + 2*i, base + 2*i + 1
                halves = base + i, base + h + i
                (x, y), (a, b) = (pair, halves) if inv else (halves, pair)
                block.append((x, y, a, b, i))
        yield block


def loop(values, tables, inv, cap=126, edges=None):
    roots, split, perm = tables
    initial, bits, growth, change = (Q*Q, 28, 2*Q, 15) if inv else (Q, 14, Q+1, 14)
    bound = initial
    cur = values if inv else [values[i] for i in perm]
    require(len(cur) == N, "wrong input length")
    stages, interior = [], None
    for level in range(9):
        h = 1 << (8-level if inv else level)
        reset = bits + change > cap
        if reset:
            require(interior is None, "extra reduction")
            interior = cur
            cur = reduce(cur)
            bound, bits = Q, 14
        for v in cur:
            v.within(bound)
        off = Word(bound*Q, bound*Q, bound*Q)
        seen, out = [], []
        for block in layout(h, inv):
            tmp = []
            for i, j, a, b, t in block:
                seen.extend((i, j))
                x, y = cur[i], cur[j]
                if inv:
                    w = split[h][t]
                    out.append((a, (x+y).scale(6145)))
                    tmp.append((b, x.scale(w) + off - y.scale(w)))
                    if edges is not None:
                        limits = [(r.low, r.high) for r in (x, y, out[-1][1], tmp[-1][1])]
                        edges.append((w, bound, *limits))
                else:
                    z = y.scale(roots[h][t])
                    out.extend([(a, x+z), (b, x+off-z)])
            out.extend(tmp)
        require(sorted(seen) == list(range(N)) and [i for i, _ in out] == list(range(N)),
                "bad stage coverage or output order")
        cur = [x for _, x in out]
        bits += change
        bound *= growth
        require(bound <= 2**bits <= 2**126, "unsafe stage")
        for v in cur:
            v.within(bound)
        stages.append(dict(h=h, reset=reset, bits=bits, exclusive=bound,
                           interval_max=max(x.high for x in cur)))
    require([s["h"] for s in stages if s["reset"]] == ([4] if inv else [256]),
            "unexpected reduction schedule")
    final = [cur[i] for i in perm] if inv else cur
    return interior, final, stages


def fixtures(src, mode):
    pk, sig = [[int(v, 16) for v in re.findall(r"0x[0-9a-f]+", block)]
               for block in re.findall(r"array!\[(.*?)\]", src[f"fixtures/{mode}.cairo"], re.S)]
    require(len(sig) == 60 and len(pk) == 29, "wrong packed lengths")
    return tuple(map(oracle.unpack, (pk, sig[:29], sig[31:])))


def replay(src, table, mode):
    pk, s1, hint = fixtures(src, mode)
    fp = src["falcon512_fast.cairo"]
    first, paths = fast(fp, table, s1)
    second, _ = fast(fp, table, hint)
    _, merged, merges = loop(list(map(canonical, s1)), table, False)
    require(reduce(merged) == reduce(first), "generic/fast disagreement")
    products = [Word(0, (Q-1)**2, a.value * b) for a, b in zip(reduce(first), pk)]
    edges = []
    interior, end, splits = loop(products, table, True, edges=edges)
    require(reduce(end) == list(map(canonical, hint)), "wrong direct product")
    return (dict(direct=[first, interior, end], hint=[first, second]), paths, edges,
            dict(generic_forward=merges, inverse=splits))


def check_vm(data, mode, streams):
    report = {}
    for kind, phases in streams.items():
        test = data["tests"][f"probe::full_{mode}_{kind}"]
        witness = test["witnesses"]
        require(len(witness) == N * len(phases), "wrong witness count")
        labels = ["forward", "interior", "final"] if kind == "direct" else ["forward", "hint"]
        for i, (label, phase) in enumerate(zip(labels, phases)):
            marker = {"interior": "::engine::reduce_pass::", "final": "::engine::intt::"}.get(
                label, "::falcon512_fast::ntt_falcon512_fast_u16_unchecked")
            for word, (pc, x, q, r) in zip(phase, witness[N*i:N*(i+1)]):
                require(marker in data["sites"][str(pc)]["func"], "wrong VM origin")
                require((int(x), int(q), int(r)) == (word.value, *divmod(word.value, Q)),
                        f"wrong {kind} {label} witness")
            report[label] = dict(samples=N, observed_min=min(x.value for x in phase),
                                 observed_max=max(x.value for x in phase),
                                 observed_bits=max(x.value for x in phase).bit_length())
    return report


def lean(paths, edges):
    require(len(set(paths)) == len(paths) == 512, "wrong paths")
    checks = []
    for path in paths:
        xs = ", ".join(f"({str(odd).lower()}, {w})" for odd, w in path)
        checks.append(f"example : Bounds.fits [{xs}] = true := by decide +kernel")
    require(len(edges) == 9 * 256, "incomplete inverse tree")
    for w, bound, x, y, even, odd in edges:
        args = f"{w} {bound} {x} {y} {even} {odd}"
        checks.append(f"example : Bounds.checkSplit {args} = true := by decide +kernel")
    code = (HERE / "Bounds.lean").read_text() + "\n".join(checks) + "\n"
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        target = Path(tmp) / "Generated.lean"
        target.write_text(code)
        subprocess.run(["lean", "-DwarningAsError=true", str(target)], check=True, cwd=HERE)
    return sha256(code.encode()).hexdigest()


def collect(repo):
    src = sources(repo)
    table = tables(src)
    cases = {m: replay(src, table, m) for m in MODES}
    streams, paths, edges, schedules = cases["shake"]
    require(cases["blake"][1:] == (paths, edges, schedules), "input-dependent schedule")
    traces, observed = {}, {}
    for role in ("stock", "integrated", "ntt"):
        raw = (HERE.parent / "nttloops" / f"{role}.json.gz").read_bytes()
        data = json.loads(gzip.decompress(raw))
        traces[role] = sha256(raw).hexdigest()
        actual = {m: check_vm(data, m, cases[m][0]) for m in MODES}
        require(not observed or observed == actual, "trace disagreement")
        observed = actual
    maxima = {}
    for label, phase in zip(("forward", "interior", "final"), streams["direct"]):
        upper = max(x.high for x in phase)
        maxima[label] = dict(minimum_bound=min(x.low for x in phase), maximum_bound=upper,
                             dividend_bits=upper.bit_length(), quotient_bits=(upper//Q).bit_length())
    return dict(perseverance=PIN, lean_source_sha256=lean(paths, edges), traces_sha256=traces,
                verified_divmods=len(traces)*len(MODES)*5*N, intervals=maxima,
                schedules=schedules, observed=observed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("perseverance", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = collect(args.perseverance)
    path = HERE / "receipt.json"
    if args.write:
        path.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    require(json.loads(path.read_bytes()) == report, "receipt mismatch")
    print(f"Verified 512 signed paths, 18 generic stages and {report['verified_divmods']} VM divmods")
