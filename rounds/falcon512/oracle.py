"""Independent polynomial evaluation and hash-to-point for the two fixtures."""
from hashlib import blake2s, sha256, shake_256
from pathlib import Path
import re

Q = 12289
N = 512


def unpack(values):
    if len(values) != 29:
        raise ValueError("packed length")
    out = []
    for v in values[:28]:
        for half in (v & (2**128-1), v >> 128):
            for _ in range(9):
                half, x = divmod(half, Q)
                out.append(x)
            if half:
                raise ValueError("packed half")
    last = values[-1]
    for _ in range(8):
        last, x = divmod(last, Q)
        out.append(x)
    if last:
        raise ValueError("packed tail")
    return out


def roots():
    # Interop order from the account encoding. Derive every root from -1.
    smaller = {x*x % Q: x for x in range(1, Q//2+1)}
    level = [Q-1]
    while len(level) < N:
        level = [v for r in level for v in (smaller[r], Q-smaller[r])]
    if len(set(level)) != N or any(pow(x, N, Q) != Q-1 for x in level):
        raise ValueError("wrong root set")
    return level


def evaluate(poly):
    # Horner's rule, O(N^2). No generated tables or NTT butterflies.
    for x in roots():
        y = 0
        for c in reversed(poly):
            y = (y*x+c) % Q
        yield y


def point(mode, msg, salts):
    prefix = b"".join(x.to_bytes(20, "little") for x in salts) + msg.to_bytes(32, "little")
    if mode == "shake":
        data = shake_256(prefix).digest(2048)
        order = "big"
    elif mode == "blake":
        data = b"".join(blake2s(prefix+i.to_bytes(4,"little")).digest() for i in range(64))
        order = "little"
    else:
        raise ValueError(mode)
    words = (int.from_bytes(data[i:i+2], order) for i in range(0, len(data), 2))
    values = [w % Q for w in words if w < 5*Q][:N]
    if len(values) != N:
        raise ValueError("fixture exceeded rejection budget")
    return values


def norm(poly):
    return sum(min(x % Q, (-x) % Q)**2 for x in poly)


def check(root, mode):
    path = root / f"crates/falcon_512/src/fixtures/{mode}.cairo"
    source = path.read_text()
    msg = int(re.search(r"fn msg\(\).*?\{\s*(\d+)", source).group(1))
    pk, sig = [[int(v,16) for v in re.findall(r"0x[0-9a-f]+", block)]
               for block in re.findall(r"array!\[(.*?)\]", source, re.S)]
    if len(sig) != 60:
        raise ValueError("bad signature length")
    h, s1, product = map(unpack, [pk, sig[:29], sig[31:]])
    xs = list(evaluate(s1))
    claimed = list(evaluate(product))
    if [(x*y) % Q for x,y in zip(xs,h)] != claimed:
        raise ValueError("bad product witness")
    def distance(value):
        return norm(s1) + norm(m-p for m,p in zip(point(mode, value, sig[29:31]), product))
    valid, invalid = distance(msg), distance(msg+1)
    if not valid <= 34034726 < invalid:
        raise ValueError("unexpected verification decisions")
    return {"sha256": sha256(path.read_bytes()).hexdigest(), "valid_norm": valid,
            "wrong_message_norm": invalid, "checked_roots": N}


if __name__ == "__main__":
    import json, sys
    print(json.dumps({k:check(Path(sys.argv[1]), k) for k in ("shake","blake")}, indent=2))
