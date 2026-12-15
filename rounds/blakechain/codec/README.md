# Canonical 2,758-byte wire decode

Plan before changes. Preserve the exact Jezero 43eb5c4cd wire layout,
all canonicality failures, returned ParsedSig, successful frames and
test observations. Compare stock 5972a12ed and 953a81ec1 with the latter
plus a codec-only patch, using the same runner and feature flags as the
opcode audit. Expect a lower cost from specializing fixed mixed-radix
groups, projecting the 120-bit low lanes in order, reusing division
remainders, and replacing checked arithmetic by exact field expressions
only when strict no-wrap bounds are established. Check independent
arbitrary-precision decoded fields and malformed inputs, record class
size, ABI and per-arm resource changes. Exclude VM extensions and protocol
changes. Assess proximity to the 10k decoder budget separately.

Additional plan. Adjacent wire reads for 36 siblings execute the dynamic
slot decoder, width lookup, masks and two-lane projection per sibling.
Test a precomputed slot projection table matching every entry in PATH_SLOTS.
Keep the original canonical path test. Compare all 144 positions against
the original decoder on independent inputs and report any class growth.

## Changes

The [source patch](codec.patch) applies to `contracts/shrincs_golf/src/codec.cairo`
only. The ABI, comparator, test assertions, hash functions and account logic
remain unchanged. The expansion is specific to this fixed wire format.

* Reverse the high lane after left-shifting by 8 bits, or 16 for the
  final group. Narrowing to u128 checks the original padding. Read eight
  complete groups at a time. The 178 u128 byte reversals still account
  for 4,272 VM steps at the current cost of 24 steps per operation.
* Decode the 1,272-bit field as 20 base-2⁶⁴ limbs. Each batch consumes
  the longest prefix of remaining radices whose product fits a u64.
  The first two batches cover 14 and 9 digits. Each of the remaining
  18 batches covers nine digits in radix 135. An upper bound on all
  inputs, including malformed ones, proves when the leading quotient
  limb is zero. The last comparison against 135⁹ rejects excess values.
* Split 30 successive wire lanes into 31 low words of 120 bits four
  times and consume the remaining nine words. The decoder reconstructs
  the middle and high coefficients separately. The metadata fields use
  literal extents. Every narrowing has a strict upper bound.
* Project the sibling stream using the 144 original slot descriptors.
  Each slot uses a division, two masks and two shifts, then combines the
  matched node bits and transmitted high coefficient. The checker derives
  every table row again from the unmodified layout. The original canonical
  path test still checks its end position.

## Measurements

[Raw counters, classes and frame hashes](cases.json) on Apple M4 Max,
macOS 15.3.1, Rust 1.97.1, one Rayon thread. Each comparison ran
A/B/B/A twice after two control executions. All 20 tests passed
on each run. The counters below include the fixture setup, constructor,
one validation and the assertion. The original chain loops remain in
all arms. Gas is a test runner estimate.

| Compiler and source | Steps | Estimated gas | Range checks | Holes | Sierra words | CASM words |
|---|---:|---:|---:|---:|---:|---:|
| Stock, original | 462,057 | 61,744,950 | 82,814 | 16,443 | 35,055 | 45,074 |
| Stock, codec patch | 395,676 | 53,676,055 | 70,270 | 13,948 | 39,900 | 56,959 |
| Integrated, original | 364,628 | 49,637,760 | 55,999 | 14,018 | 32,109 | 35,588 |
| Integrated, codec patch | 309,086 | 42,879,175 | 47,852 | 9,282 | 34,157 | 38,534 |

The integrated compiler saves 55,542 steps from this source change
on each of the four validations. The total cost attributed to functions
in the codec module falls from 74,474 to 19,294 steps on the default
signature. Group unpacking, limb permutation, mixed-radix conversion and
metadata reconstruction together still take 14,273 steps, above the 10k
target. The test that checks decoded reference fields falls from
63,901 to 14,950 steps including assertions. These comparisons overlap.

All four variants use the same ABI and entry points. The ordered 2,262
message blocks and corresponding digest outputs agree on each of the
four signatures. The patch increases both [artifact sizes](sizes.json)
on each compiler. The malformed-group rejection test also increases holes
from 3,243 to 5,578 on the integrated compiler and from 1,959 to 9,662 on
stock. This was the only counter regression in either paired 20-test
comparison. The new Sierra and compiled class hashes are in
`cases.json → results → patched → classes` for the integrated compiler
and `stock_patched` for upstream.

## Assurance and reproduction

[Codec.lean](Codec.lean) checks the padding and byte reversal identities,
two-lane split, 129-bit node recomposition, bounded division recurrence,
fixed schedules, final canonicality test, mixed-radix grouping and sibling
assembly. The theorems are arithmetic rules. They assume the byte-reversal
and arithmetic primitives implement their mathematical specifications.
They do not establish the correctness of the compiler or every generated
instruction. [Review](review.py) checks the emitted source schedules and
tables against their original layout, binds test source and input digests,
and rechecks deterministic run order and results.

[Additional Cairo controls](controls.json) compare all decoded fields,
including the private lanes and high digits, against a test-only copy
of the original decoder. The tests cover all four signatures, 62 synthetic
inputs around mixed-radix and aggregate bounds, an overflow in each
of the 89 groups separately, and wrong-length inputs. They exercise all
144 sibling projections on each reference and both accepted extreme
synthetic inputs. Both compiler builds passed all 30 tests in this harness.
The measurements above excluded these extra tests.

From this directory set `J` to the Jezero checkout with the pinned commit,
and `O` to the parent audit’s opcode driver directory. The review is
offline and needs elan with Lean 4.36.0 installed. The machine record in
the measurement captures the default Lean version separately.

```sh
python3 -B review.py "$J"
git -C "$J" apply --check "$PWD/codec.patch"
```

For fresh captures use new output paths and the exact audit observer and
export binaries. The test and class sources are materialized in temporary
directories. The size check compares fresh artifact bytes to the stored
execution record.

```sh
export RAYON_NUM_THREADS=1
python3 -B measure_codec.py "$J" "$O" /tmp/codec-cases.json
python3 -B controls.py "$J" "$O" /tmp/codec-controls.json
python3 -B sizes.py "$J" "$O" /tmp/codec-sizes.json
```
