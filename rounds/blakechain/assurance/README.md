# Independent chain verification

Plan before capture. Recover all inputs to the pinned RV64 verifier’s HASH
oracle from the four existing BLAKE2s fixtures at Jezero 43eb5c4cd. Expect
one 64-byte final compression per call and 2,262 calls per accepted message.
Compare the specialized descriptor path against the original oracle inputs
and independent hashlib outputs. Require deterministic layout and reduction
under the guard exception and descending absorbing pair cursor. Check bad
witnesses and malformed inputs. No VM, gas or prover claims follow from
this oracle. The comparison does not use the Cairo compiler or its outputs.

## Independent replay

[Capture](capture.py) runs only verification, using the four unchanged
[Jezero public vectors](https://github.com/teddyjfpender/jezero/tree/43eb5c4cdb424fe5ca18fadb52fbabe0d2b13aeb/vectors/shrincs-golf).
The [image source](https://github.com/Layr-Labs/shrincs.golf/tree/721eb1ef768d7a80b1fe85584948f258de0e18c6)
is the promoted submission, Apache-2.0. The replay uses Jezero’s Unicorn
2.1.4 adapter with Python’s unkeyed hashlib.blake2s returning 32 bytes.
The image manifest, exported executable and data hashes, exit status,
compression counts and RV64 instruction counts have to match the pins.

[oracle.bin.gz](oracle.bin.gz) contains each 64-byte message block in
execution order, first for the default message, then for 1, 5 and 8.
The 579,072 decompressed bytes have SHA-256
`ae50a8f18b729f6b8127aeaa60df3ef91924d9dc8b44578cccbd5c5a6da6b107`.
The file contains public verification inputs only. Two independent
captures with this environment agreed byte for byte.

| Message | Guard | Ordinary WOTS | Absorbing WOTS | Nonempty calls | Other compressions |
|---|---:|---:|---:|---:|---:|
| Default | 483 | 1,511 | 176 | 170 | 92 |
| 1 | 483 | 1,406 | 281 | 166 | 92 |
| 5 | 483 | 1,449 | 238 | 174 | 92 |
| 8 | 483 | 1,449 | 238 | 165 | 92 |

Each accepted verification uses 2,170 chain compressions and 92 others.
The number of nonempty calls excludes zero-length chains, which leave
no HASH record. The total is 2,262 native finalizations if each block
is dispatched individually.

[Replay](replay.py) records the exact sequence of input bytes and checks
the message and root bindings. It derives WOTS start nodes directly
from each signature using Python integers. It reconstructs each layer’s
ordinary endpoints, including unchanged nodes, before checking the
absorbing pair reads. Each guard starts from the captured frame. The
[descriptor relation](checked.py) checks all 8,680 chain frames and
675 nonempty outputs against this reference. The [verification report](proof.json)
records 34,511 rejected model mutations, including stale inputs, shifted
pair addresses, altered words, altered results, wrong termination,
out-of-range remainders and quotients that would wrap modulo the Cairo
field. Additional synthetic cases exercise no-op calls, full-length
chains and the special guard’s first step with radix 143. None of these
four signatures takes that special step.

## Lean scope

[Chain.lean](Chain.lean) quantifies over a deterministic final compression
function on a single block. It proves that the specified relation accepts
exactly the canonical trace of `stop - start` transitions. The theorem
`equivalent` relates the five-word output to a second formulation using
129-bit integer nodes, a 64-bit header, the whole digest and a cyclic
decrementing row cursor. The proof bounds frame words, row addresses
and output states and establishes the uniqueness of the constrained
quotients and remainders even for a field equality. It assumes immutable,
typed, readable input memory, fixed output pointer, the checked descriptor
and correctly implemented unkeyed final compression. The RV64 capture,
Python decoder, compiler, VM dispatch, allocation, gas, AIR and the
complete signature scheme remain outside this theorem.

## Reproduce

From this directory with `J` pointing at the pinned Jezero checkout,
Python 3.10+ and Lean 4.36.0 installed through elan, replay offline.

```sh
python3 -B verify.py "$J" > /tmp/chain-proof.json
cmp proof.json /tmp/chain-proof.json
```

For a fresh capture use the [Jezero image setup](https://github.com/teddyjfpender/jezero/blob/43eb5c4cdb424fe5ca18fadb52fbabe0d2b13aeb/bench/shrincs-golf/README.md)
to create `shrincs_scratch/images` and its sibling virtual environment.
Run from this directory with a fresh output path.

```sh
"$shrincs_scratch/venv/bin/python" -B capture.py "$J" "$shrincs_scratch/images" "$shrincs_scratch/fresh.gz"
gzip -dc "$shrincs_scratch/fresh.gz" > "$shrincs_scratch/fresh.bin"
gzip -dc oracle.bin.gz | cmp - "$shrincs_scratch/fresh.bin"
```
