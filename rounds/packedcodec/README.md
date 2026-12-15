# Packed SHRiNCS codec

Plan before pilot. Start with the two arms in framefusion (64,626
simulated validation steps, 258,087 portable). Keep the wire bytes,
canonicality checks, account ABI and compression order frozen. Change
only codec.cairo. Try word masks, fixed field rescaling on exact
multiples, packed middle bits and shared metadata extraction. Evaluate
the cost of the byte permutation separately. Retain the original strict
group limits and exact arbitrary-precision mixed-radix check. Use both
existing observers, compare classes, ABI and four frame transcripts,
compare against the independent decoder including malformed input and
boundary padding and prove arithmetic identities in Lean. Record failures.

## Result

Validation on Apple M4 Max, macOS 15.3.1, Rust 1.97.1, one Rayon thread.
Each [framefusion](../framefusion) control and candidate ran twice, in
ABBA order per backend. The stock row comes from the original [opcode
audit](../blakechain/audit.json). Counters include setup, constructor,
one validation and assertions. Gas is the test-runner estimate. The
experimental arm uses the chain simulator. The portable arm executes
2,262 ordinary native finalizations, and passes the default libfunc list.

| Arm | Steps | Gas estimate | Range checks | Holes | CASM words |
|---|---:|---:|---:|---:|---:|
| Original stock | 462,057 | 61,744,950 | 82,814 | 16,443 | 45,074 |
| Portable control | 258,087 | 36,652,455 | 39,027 | 8,059 | 53,844 |
| Portable candidate | 255,675 | 36,333,135 | 38,807 | 7,499 | 56,930 |
| Simulated control | 64,626 | 39,867,863 | 10,428 | 1,835 | 49,438 |
| Simulated candidate | 62,214 | 39,548,543 | 10,208 | 1,275 | 52,524 |

The codec changes save 2,412 validation steps on each arm (0.93%
portable, 3.73% simulated). The three alternate accepted cases saved
2,412, 2,414 and 2,414 steps each. CASM grows by 3,086 words and Sierra
by 2,057 portable or 2,050 simulated. The isolated
`matches_reference_paths_in_all_routes` test grows from 2,229 to 4,508
holes on both backends. This was the only counter increase across the
paired 20-test comparisons. The simulated arm still exceeds 36k by
26,214 steps. The simulator needs experimental support and its costs
are provisional. These numbers do not establish node or prover latency.

[Full receipt](results.json) including class hashes and ABI.

| Backend | Class hash |
|---|---|
| Portable Sierra | `0x647d5730457febaed51a6172752ea49643a32cc69ce86cd1ccb1e4a402cf310` |
| Portable compiled | `0x733436cf8c4381dbe1cfd20df4738c13f5ac444cd370c35e3edb7a7489fd2b9` |
| Simulated Sierra | `0x3768b3adba00e450d7bedb1a2ba867ed74516f74967f2325cae7c3c0507027d` |
| Simulated compiled | `0x4167692b8ccaadda3f98cea67d487583f15885f7e50c9cb2936c11c85deff88` |

## Mechanism and assurance

- Replace per-sibling division by a mask in the original word position
  and a precomputed field multiplier. The masked word is a multiple of
  the divisor. Each generated multiplier times that divisor equals the
  original scale in the field. [Packed.lean](Packed.lean) proves that
  cancellation recovers the integer result when it fits. The checker
  independently derives all 144 rows from the original wire slots and
  verifies these conditions for each row.
- Keep a suffix of the path table per route, read consecutive lanes
  together and inline the projection. Unroll the path-offset prefix.
  Read 16 metadata digits together and consume the remaining 133 chain
  and 36 high digits with one cursor. The proof covers consecutive
  elements, suffix indexing, cursor arithmetic and the prefix rewrite.
- Use four groups of 22 full words and the original shorter final word.
  The proofs cover full-word index coverage and uniqueness. The
  [previous proofs](../blakechain/codec/Codec.lean) still apply to
  each unchanged padding check, the radix recurrence and wire assembly.
  No input witness, hint or new opcode is introduced. These proofs
  establish the arithmetic and indexing rules under their stated
  assumptions. They do not verify the compiler or end-to-end class.

[Additional controls](controls.json) passed on both backends, 32/32
tests each. A private test copy compares all fields and sibling routes
against the independent original Jezero 43eb5c4cd decoder. Cases cover
the four references, 62 generated arbitrary-precision boundary inputs,
zero and overlong signatures, individual first-overflow values and the
maximum field element at every one of 89 positions, plus layer offsets
at all 16 threshold combinations. Original account tests replayed every
one of 9,048 ordered frames and BLAKE2s outputs per arm per repetition.

## Prior attempts and remaining cost

[Single-pass pilots](pilots.json) record the unsuccessful alternatives.
The first rewrite of all chain lanes (`base`) grew validation by 27
steps. The projected sibling mask alone (`ponly`) saved 415. Inlining
that operation (`pi`) brought the saving to 1,459. Fully unrolling
input words and chain unpacking (`piulamd`) reached 62,146 steps
but expanded simulated CASM to 68,949 words. A narrower table slice
with extra middle-bit masks (`pilsrnhxm`) reached 62,126 steps at
1,102 bitwise uses and 39,595,232 estimated gas. The selected variant
retains suffix indexing, uses 969 bitwise calls and costs less gas.

The trace still attributes 6,386 steps to group unpacking. The unchanged
178 byte reversals each lower to four bitwise stages in
`crates/cairo-lang-sierra-to-casm/src/invocations/int/unsigned128.rs`.
The 712 bitwise uses follow directly from this static instruction count.
The trace does not separately time an individual reversal. Further
work on that lowering would need separate compiler and cost checks.

## Reproduction

From this directory with the pinned framefusion source and its binaries.

```sh
export RAYON_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
O="$(cd ../../workspace/chainrun/opcode && pwd)"
J="$(cd ../../../starknet-zig && pwd)"
T="$(mktemp -d)"
python3 prepare.py "$O/fusion/round/ordinary" "$T/example"
elan run leanprover/lean4:v4.37.0 lean -DwarningAsError=true Packed.lean
python3 check.py "$O" "$J" >"$T/controls.json"
cmp controls.json "$T/controls.json"
python3 compare.py "$O" "$J" "$T/run" "$T/results.json"
```
