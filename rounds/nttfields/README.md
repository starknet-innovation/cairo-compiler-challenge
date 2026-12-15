# Preserving bounded values through checked field operations

## Plan before measurement

Start from 5dc08c62a and the unchanged Falcon verification source of the
adjacent round. Inspect generated IR on successful and failing paths around
each checked cast and modulus operation. Treat the external proof in
[nttranges](../nttranges/) as guidance, never a compiler precondition. The
compiler must recover facts solely from actual type checks and SSA flow.
Attempt to eliminate a redundant cast or narrow results on the successful
branch while retaining the original failure behavior. A generic arithmetic
reduction with better evidence on the same path may replace this attempt.
Never infer a bounded integer from a raw field or an unchecked parameter.

Use the metered compiler's default options and retain every source gas
operation. Compare unchanged full direct and hint probes on both hash
profiles. Report VM steps, gas estimates, range checks and holes against
the parent and stock. Preserve failed experiments. An accepted candidate
must have a Lean rule proof, negative controls and the full decision
matrix before class and signer qualification. No change to the VM or
external verifier, no source-level transform and no user-defined trusted
primitive are planned.

## Paused at user request, incomplete evidence

The local compiler commits are 8344a6576 (signed differences) and
8ec6f30d5 (typed collections, including the hoist guard). On Apple M4 Max,
one comparison of unmodified Falcon against 5dc08c62a passed all 44 probes
on both compilers. The following counters are exploratory, with default
metering. The stock control and interleaved runs were stopped early.
No complete stock comparison, class hashes, signature differential gate,
ordered VM witness review, class ZIP or throughput claim is available for
this round. The probe source in Observe.rs and observe.py is unfinished.
Do not deploy or promote this candidate from this evidence.

| Full verification | Steps before → after | Estimated gas before → after | Range checks before → after | Holes before → after |
| --- | ---: | ---: | ---: | ---: |
| SHAKE direct | 345029 → 342439 | 51785738 → 51433678 | 58044 → 56749 | 7498 → 7257 |
| BLAKE2s direct | 177682 → 175098 | 19960510 → 19609230 | 22683 → 21391 | 6526 → 6282 |
| SHAKE hint | 257618 → 257076 | 43012998 → 42937418 | 51672 → 51401 | 9961 → 9720 |
| BLAKE2s hint | 90271 → 89735 | 11187770 → 11112970 | 16311 → 16043 | 8989 → 8745 |

Distance.lean proves the sign split and endpoint bounds. Collections.lean
proves the bounded digit, accumulator and chunk correspondence. Both
checked with Lean. The Rust implementation and source-to-proof mapping
remain trusted. The new typed helpers require a checked producer, empty
initial array, private return flow and matching consumer casts. They leave
the original entry points independently callable. The measurements assume
sufficient gas and no gas introspection. No source withdrawal was removed.

The first post-trim pilot incorrectly accepted a redirected call with a
hoisted invariant. The preserve_hoisted_scalar test in fixture reproduced
that wrong answer. The guarded revision refuses scalar and indexed hoists
even when arity and types match. All seven independent Cairo cases passed
with both parent and guarded compiler. The two Rust crates passed formatting,
Clippy and 190 release library tests. The separate threshold pilot saved
steps on the hint path only and was excluded. The pilots directory contains
exploratory logs, including the rejected hoist run, for review only.
