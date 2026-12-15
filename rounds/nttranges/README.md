# Falcon-512 whole-transform range certificates

Before checking any quantitative result, follow the full generated forward
operation graph and every inverse stage, including temporary arrays, permutation,
lazy reduction, signed field intermediates, and the successful canonical input
decoder. The existing direct verifier is the target. Keep the generic forward
loop separate from the generated forward graph actually used. A proved canonical
caller may permit eliminating redundant cast failures or narrowing reduction
witnesses. A generic claim from caller-supplied bounds would be unsound.

Use the exact Perseverance tree and stock, integrated and loop-modulus traces
recorded in the Falcon rounds. Require a Lean-checked interval transfer for
all valid inputs, an executable check of all 512 positions and rejection of
altered loops or unsafe bounds. Track actual counts separately from theoretical
bounds. The checker is external to the Rust compiler. No new throughput or
gas improvement is claimed by this round.

## Results and limits

The [receipt](receipt.json) covers the OpenZeppelin verifier used by the
[full Falcon-512 round](../falcon512/) at Perseverance
`5343a76c2c725b664b13525823ddb5e19190141b`. The pins include the engine,
packing functions, generated graph, bit reversal, twiddle tables and fixtures.
Successful base-12289 decoding supplies the canonical input ranges. Neither
the unchecked u16 entry point nor the caller's `input_bits` and
`input_bound` establish these premises by themselves.

| Direct verification phase | Reductions | Scalar dividend bound in bits | Per-index dividend / quotient bits | Observed max bits, SHAKE / BLAKE2s |
| --- | ---: | ---: | ---: | ---: |
| Signed generated forward | 512 | — | 122 / 109 | 122 / 121 |
| Inverse after six levels | 512 | 115 | 114 / 101 | 114 / 114 |
| Inverse after nine levels | 512 | 58 | 57 / 43 | 57 / 57 |

Widths are for unsigned values **before** division by 12289, or the resulting
quotient where indicated. They are sufficient widths, with no assumption
that every point in a computed interval is reachable. The hinted verifier
has two forward transforms and no inverse. All 15,360 ordered divmod triples
agree with [recorded VM witnesses](../nttloops/) for stock, integrated and
loop-modulus builds, including both variants of both fixtures. The concrete
traces expose the reductions. Intermediate butterflies are replayed in the
model, without an assumption that their execution was independently traced.

* The 6,912 generated operations feed 512 signed expressions. Each of nine
  levels combines disjoint input sets with the same root path. Use integer
  representatives modulo the Cairo prime until the shift, which is divisible
  by 12289. Shifted values range from 228 through
  4610229656480558268426730215781171428. The lower endpoint is attainable.
  Replacing just the negative-coefficient inputs of that vector from 12288
  to 12289 still fits u16 but crosses zero and wraps above 2^128 in Cairo.
* For the inverse, both factors of every pointwise product are canonical.
  Start with the exclusive bound B = 12289², scale it by 24578 per split,
  and add B × 12289 on each subtracting branch **using the actual B**.
  Tightening that offset alongside the inferred range would change the
  computation. Reduce before half-width 4 and reset B to 12289. Check the
  chunked, scalar, temporary odd-half and final adjacent-pair layouts,
  and the fused bit-reversed narrowing at the end.
* The generic forward loop is a separate model check. Start at B = 12289,
  grow by 12290 and reduce before half-width 256. Its output agrees with the
  generated forward graph and an independent Horner evaluation on both inputs.
  This loop does not contribute to the measured direct-verifier step count.

## Assurance boundary

[Bounds.lean](Bounds.lean) proves the canonical digit step, product bound,
induction over arbitrary permitted reduction schedules, non-wrapping
offset arithmetic, signed-field correspondence through the shift,
and per-index inverse interval transfer. The checker generates Lean kernel
decisions for all 512 signed output paths and all 2,304 pairs of inverse
output intervals. A wrong endpoint is a failing kernel test. The receipt
records the combined Lean input digest.

The source-to-model mapping, interval wiring, fixture decoding and VM trace
extraction remain trusted. Python checks pinned source digests, matches
every forward arithmetic definition, validates twiddles and coverage, and
models the reviewed split and merge loops. This is an external certificate,
not a compiler pass or a proof of the generated machine code. A change to
the reviewed loops requires fresh correspondence review.

## Lowering opportunity

In `cairo-lang-lowering/src/optimizations/const_folding`, preserve the
successful decoder's bounded element types through upcasts, immutable
spans and array construction. Specialize only when every entry and backedge
satisfies the recurrence, including conditional reductions and the true
offset value. Use a signed field interval for the straight-line graph.
Pass validated bounds into a checked specialization and keep the original
cast and failure semantics on all other paths. A class verifier must be
able to re-establish any assumptions used to erase checks.

At most 1,536 successful narrowing sites per direct call and 1,024 per
hinted call are candidates. These counts are dynamic visits, not a measured
saving. Narrowing the dividend type alone does not shorten the existing
`KnownSmallRhs(Some(12289))` template in
`cairo-lang-sierra-to-casm/src/invocations/int/bounded.rs`. Preserve the
quotient range check and both remainder checks. Without the quotient check,
dividing the field prime by 12289 supplies a second field-consistent witness
for dividend zero. A smaller dividend bound does not prevent this.

## Replay

Use Python 3, Git, Lean 4.37.0 with Std, and a Perseverance checkout
containing the pinned commit. Git reads the commit directly. Run from this
directory with a sibling checkout of Perseverance or adjust its path.

```sh
python3 -B check.py ../../../perseverance
python3 -B test_check.py ../../../perseverance
```

The first command regenerates and compares the receipt in memory, and
`--write` is available for reviewed updates. Negative tests include changed
source, bad twiddles, missing lanes, invalid reduction schedules, false
caller-supplied bounds, noncanonical digits, an incorrect interval and a
tampered VM quotient.
