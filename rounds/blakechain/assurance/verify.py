"""Replay Lean proofs, all four oracle captures, boundary cases and rejected witnesses."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
import argparse
import hashlib
import json
import subprocess

from checked import Call, Pointer, W, relation, require
from replay import HERE, calls, replay, transcripts, unpack_node


def edge(kind, layer, depth, start, end, row_count):
    maximum = (W-1, W-1, W-1, W-1, 1)
    header = kind*256 + layer*4096 + 4095*65536 + depth*2**28
    descriptor = (header % W, header // W, W-1, W-1, start, end, row_count, *maximum)
    rows = tuple((i, 1, 2, 3, i % 2, *maximum) for i in range(row_count))
    return Call(descriptor, rows, Pointer(2, 0), Pointer(2, 10*row_count), Pointer(5, 3))


def boundaries():
    """Round trip the special 143 step, empty loops and maximal dimensions."""
    guard = edge(3, 14, 2, 0, 19, 0)
    unary = edge(0, 2, 17, 0, 53, 0)
    even = edge(0, 0, 20, 0, 53, 9)
    odd = edge(0, 3, 21, 0, 42, 10)
    cases = [guard, unary, even, odd]
    for call in cases:
        proof = relation(call)
        relation(call, proof)
        stop = call.descriptor[5]
        empty = replace(call, descriptor=(*call.descriptor[:4], stop, *call.descriptor[5:]))
        result = relation(empty)
        require(result.steps == () and result.output == call.descriptor[7:], "empty chain")
        relation(empty, result)
    # Independently form the special guard block using the eight u64 frame format.
    h = 3*256 + 14*4096 + 4095*65536 + 2*2**28 + 2**40
    block = h.to_bytes(8, 'little') + b'\xff'*24 + bytes(32)
    raw = int.from_bytes(hashlib.blake2s(block).digest(), 'little')
    word = (raw >> 128) % 2**64
    require(word % 143 != word % 135, "special case not distinguishing")
    first = unpack_node(raw % 2**121 + (word % 143)*2**121)
    all_steps = relation(guard)
    require(all_steps.steps[0].after == first, "guard modulus")
    tail = replace(guard, descriptor=(*guard.descriptor[:4], 1, 19, 0, *first))
    require(relation(tail).steps == all_steps.steps[1:], "special step repeated")
    for call in (odd, even):
        cursor = (3*2 + call.descriptor[5] - 1) % len(call.rows)
        for row in relation(call).steps:
            require(row.address == Pointer(2, 10*cursor), "cursor")
            cursor = (cursor or len(call.rows)) - 1
    return cases


def update(xs, i, value):
    return (*xs[:i], value, *xs[i+1:])


def invalid_calls(cases):
    guard, unary, even, odd = cases
    for call, i, value in [
        (guard, 0, guard.descriptor[0]+1), (guard, 0, 15*4096+3*256),
        (guard, 0, 4*2**28+3*256), (guard, 0, 7*256), (guard, 1, 2),
        (guard, 2, -1), (guard, 3, W), (guard, 4, 20), (guard, 5, 20),
        (guard, 6, 9), (guard, 11, 2), (unary, 0, 4*4096),
        (unary, 5, 54), (unary, 6, 9), (odd, 5, 43), (odd, 6, 9),
        (even, 0, 5*2**28), (even, 6, 0), (even, 6, 10),
    ]:
        yield replace(call, descriptor=update(call.descriptor, i, value))
    yield replace(even, descriptor=even.descriptor[:-1])
    yield replace(even, descriptor=(*even.descriptor, 0))
    yield replace(odd, rows=odd.rows[:-1])
    yield replace(even, rows=(*even.rows, even.rows[0]))
    yield replace(even, limit=Pointer(3, 90))
    yield replace(even, limit=Pointer(2, 89))
    yield replace(even, limit=Pointer(2, 91))
    yield replace(even, base=Pointer(2, -1))
    yield replace(even, base=Pointer(2, 2**64-90), limit=Pointer(2, 2**64))
    yield replace(even, output=Pointer(2, 2**64-4))
    for idx in range(10):
        row = update(odd.rows[0], idx, 2 if idx % 5 == 4 else W)
        yield replace(odd, rows=update(odd.rows, 0, row))
    # Even an unvisited row in a zero-length chain is required to be well typed.
    yield replace(odd, descriptor=update(odd.descriptor, 4, 42), rows=(*odd.rows[:-1], (0,)*9))


def attacks(proof):
    yield "truncation", replace(proof, steps=proof.steps[:-1])
    yield "extension", replace(proof, steps=proof.steps+proof.steps[-1:])
    yield "pointer", replace(proof, address=Pointer(99, 0))
    yield "output", replace(proof, output=update(proof.output, 4, proof.output[4]^1))
    i = len(proof.steps)//2
    step = proof.steps[i]
    changed = [("counter", replace(step, counter=step.counter+1)),
               ("address", replace(step, address=Pointer(11, 2)))]
    for field in ("frame", "digest", "after", "residue", "trunc", "split"):
        original = getattr(step, field)
        for j, word in enumerate(original):
            changed.append((field, replace(step, **{field: update(original, j, word ^ 1)})))
    # Satisfy a field equality using an unbounded quotient or an unreduced remainder.
    p = 2**251 + 17*2**192 + 1
    q, r = step.residue
    changed.append(("field-wrap", replace(step, residue=(q+p, r))))
    changed.append(("remainder-range", replace(step, residue=(q-1, r+135))))
    for field, bad in changed:
        yield field, replace(proof, steps=update(proof.steps, i, bad))


def verify(jezero):
    cases = boundaries()
    rejected = Counter()
    guard = cases[0]
    truth = relation(guard)
    step = truth.steps[0]
    raw = step.digest[4] + W*step.digest[5]
    for bad in (replace(step, counter=False), replace(step, residue=divmod(raw, 135)),
                replace(step, after=update(step.after, 4, float(step.after[4])))):
        try:
            relation(guard, replace(truth, steps=update(truth.steps, 0, bad)))
        except ValueError:
            rejected["special"] += 1
        else:
            raise ValueError("bad special step accepted")
    for bad in invalid_calls(cases):
        try:
            relation(bad)
        except ValueError:
            rejected["malformed-call"] += 1
        else:
            raise ValueError(f"invalid descriptor accepted {bad}")
    for name, signature, blocks in transcripts(jezero):
        for _, call, _, _ in calls(name, signature, blocks):
            proof = relation(call)
            for field, bad in attacks(proof):
                try:
                    relation(call, bad)
                except ValueError:
                    rejected[field] += 1
                else:
                    raise ValueError(f"accepted {field} mutation")
            # Alter the index, address and seed while preserving the old trace.
            for j in (0, 2, 3, 7, 8, 9, 10, 11):
                desc = update(call.descriptor, j, call.descriptor[j] ^ (65536 if j == 0 else 1))
                altered = replace(call, descriptor=desc)
                altered.layout()
                try:
                    relation(altered, proof)
                except ValueError:
                    rejected["stale-input"] += 1
                else:
                    raise ValueError("stale input accepted")
            if call.rows:
                row = (proof.steps[0].address.offset - call.base.offset) // 10
                rows = update(call.rows, row, update(call.rows[row], 0, call.rows[row][0]^1))
                altered = replace(call, rows=rows)
                altered.layout()
                try:
                    relation(altered, proof)
                except ValueError:
                    rejected["stale-pair"] += 1
                else:
                    raise ValueError("stale pair accepted")
    return dict(accepted=replay(jezero), rejected=dict(rejected), total=sum(rejected.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('jezero', type=Path)
    args = parser.parse_args()
    result = verify(args.jezero)
    proof = subprocess.check_output(
        ['elan', 'run', 'leanprover/lean4:v4.36.0', 'lean', '-DwarningAsError=true', 'Chain.lean'],
        cwd=HERE, text=True)
    for theorem in ('equivalent', 'chain', 'sound'):
        require(f"'BlakeChain.{theorem}' depends on axioms:" in proof, 'missing proof')
    for line in proof.splitlines():
        axioms = set(line.split('depends on axioms: [')[1].rstrip(']').split(', '))
        require(axioms <= {'propext', 'Classical.choice', 'Quot.sound'}, 'unexpected axiom')
    result['lean'] = proof.splitlines()
    print(json.dumps(result, sort_keys=True, indent=2))
