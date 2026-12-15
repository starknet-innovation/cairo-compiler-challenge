"""Executable integer relation for SPEC.md. Trusted operation is BLAKE2s-256 on one 64-byte frame."""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

W = 1 << 32
B = 1 << 25
ZERO = (0,) * 5


def require(cond, message):
    if not cond:
        raise ValueError(message)


def nat(x):
    return type(x) is int and x >= 0


def words(xs, n):
    require(len(xs) == n and all(nat(x) and x < W for x in xs), "u32 vector")


def node(xs):
    words(xs, 5)
    require(xs[4] < 2, "node high bit")


@dataclass(frozen=True)
class Pointer:
    segment: int
    offset: int

    def valid(self):
        return nat(self.segment) and nat(self.offset) and self.offset < 1 << 64


@dataclass(frozen=True)
class Call:
    descriptor: tuple
    rows: tuple
    base: Pointer
    limit: Pointer
    output: Pointer

    def layout(self):
        words(self.descriptor, 12)
        low, hi, _, _, start, end, pairs = self.descriptor[:7]
        node(self.descriptor[7:])
        require(hi <= 1 and low % 256 == 0, "noncanonical header")
        kind, layer, depth = (low >> 8) & 15, (low >> 12) & 15, (low >> 28) + hi * 16
        require(start <= end <= 53, "step bounds")
        ordinary = 18 + layer % 2
        if kind == 3:
            require(layer <= 14 and depth <= 3 and end <= 19 and pairs == 0, "guard shape")
        else:
            require(kind == 0 and layer <= 3 and end <= (53 if layer % 2 == 0 else 42),
                    "WOTS shape")
            require(depth < ordinary + 3, "chain index")
            expected = 0 if depth < ordinary else (ordinary + 1) // 2
            require(pairs == expected, "pair count")
        require(all(p.valid() for p in (self.base, self.limit, self.output)), "pointer")
        require(self.limit == Pointer(self.base.segment, self.base.offset + 10 * pairs)
                and len(self.rows) == pairs, "pair span")
        require(self.output.offset + 4 < 1 << 64, "output overflow")
        for row in self.rows:
            node(row[:5])
            node(row[5:])
        return kind, layer, depth, ordinary


@dataclass(frozen=True)
class Step:
    counter: int
    address: Pointer | None
    frame: tuple
    digest: tuple
    residue: tuple
    trunc: tuple
    split: tuple
    after: tuple


@dataclass(frozen=True)
class Witness:
    steps: tuple
    address: Pointer
    output: tuple


def relation(call, witness=None):
    """Generate or validate the witness against a fixed call and immutable memory."""
    kind, layer, depth, ordinary = call.layout()
    lo, hi, al, ah, start, end, pairs = call.descriptor[:7]
    state = call.descriptor[7:]
    if witness is not None:
        require(len(witness.steps) == end - start, "termination")
        node(witness.output)
        require(witness.address.valid(), "output address")
        for item in witness.steps:
            require(nat(item.counter), "counter")
            require(item.address is None or item.address.valid(), "pair address")
            words(item.frame, 16)
            words(item.digest, 8)
            node(item.after)
    steps = []
    for s in range(start, end):
        address = None
        left = right = ZERO
        if pairs:
            idx = (3 * (depth - ordinary) + end - 1 - s) % pairs
            address = Pointer(call.base.segment, call.base.offset + 10 * idx)
            left, right = call.rows[idx][:5], call.rows[idx][5:]
        upper = hi + 2 * s + 256 * (state[4] + 2 * left[4] + 4 * right[4])
        frame = (lo, upper, al, ah, *state[:4], *left[:4], *right[:4])
        digest = struct.unpack("<8I", hashlib.blake2s(struct.pack("<16I", *frame)).digest())
        m = 143 if (kind, layer, depth, s) == (3, 14, 2, 0) else 135

        def division(n, d, name):
            if witness is None:
                return divmod(n, d)
            q, r = getattr(witness.steps[s-start], name)
            require(nat(q) and nat(r) and q < 1 << 64 and r < d and n == q*d + r, name)
            return q, r

        residue = division(digest[4] + W*digest[5], m, "residue")
        trunc = division(digest[3], B, "trunc")
        split = division(residue[1], 128, "split")
        state = (*digest[:3], trunc[1] + B*split[1], split[0])
        node(state)
        steps.append(Step(s, address, frame, digest, residue, trunc, split, state))
    expected = Witness(tuple(steps), call.output, state)
    if witness is not None:
        require(witness == expected, "counter, pointer, frame, compression or result")
    return expected
