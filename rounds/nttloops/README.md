# NTT loop ranges and modulus propagation

## Plan before measurement

Use Cairo upstream 5972a12ed and the integrated fork 953a81ec1 as distinct
baselines. Inspect the complete direct Falcon-512 verification path from
the adjacent falcon512 round before selecting a rewrite. The forward NTT
has generated straight-line butterflies and explicit bounded reductions,
whereas the inverse transform uses nested generated loops, conditional
intermediate reduction and dynamic config fields. Attribute their
executed steps separately. The user target is at least 3× fewer total
steps from the compiler alone.

Investigate deriving invariants from loop entry values and every recursive
edge. Use only checked shapes or types and closed immutable values as
premises. In particular, eliminate dynamic divrem by an unchanged modulus
only when its value is proved for the whole loop. Treat source comments
about input bounds as untrusted. Reject mutated divisors, widened
backedges, unmatched edges, reordered effects, changes in output order,
or unproved arithmetic. Keep dynamic and out-of-range fallback behavior.
Check for increased code size, class incompatibility, gas regressions and
more memory holes.

Use the host and input pins from the Falcon round. Compare execution
steps, range checks, memory holes, estimated gas and class hashes in
paired controls and repeated comparisons. Require arithmetic and loop
invariance proofs in Lean, differential tests including negative controls,
release tests for affected crates, and inspection of real emitted Sierra.
Any focused fixture or static bound is separate from the acceptance
measurement. No change to the VM, judge or external verifier is planned.

## Invariant divisors

The [compiler patch](loop-modulus.patch) applies to `953a81ec1` and produces
the tree of `b9d3ecdc0`. A generated loop can have several arguments that
are constant on entry. The starting index and empty array usually change
immediately. The new pass isolates a divisor whose SSA value survives
**every** recursive edge. It asks the existing specializer for a variant
with only this slot bound and checks that the variant calls itself and uses
bounded division. Dynamic values, changed edges, disabled libfuncs and failed
checks fall back to existing lowering. The rule is general for integer
divisors between 2 and 2¹²²−1. It proves a singleton invariant, with the
resulting quotient and remainder bounds. It does not infer arbitrary
inductive bounds on arrays of felt252 coefficients.

The adjacent [Falcon round](../falcon512/README.md) provides the full
44-case controls, two ABBA repetitions, independent signer comparisons
and [class hashes](../falcon512/ntt/classes.json). Measured on an Apple
M4 Max, with the same inputs and one Rayon thread. Counts include the
complete verifier test and its harness. Gas is the test runner estimate.

| Direct test | Compiler | Steps | Gas | Range checks | Holes |
|---|---|---:|---:|---:|---:|
| SHAKE | stock 5972a12ed | 413,816 | 60,358,508 | 72,617 | 7,015 |
| SHAKE | integrated 953a81ec1 | 363,225 | 53,728,218 | 59,068 | 7,498 |
| SHAKE | b9d3ecdc0 | 358,037 | 53,086,538 | 58,044 | 7,498 |
| BLAKE2s | stock 5972a12ed | 205,778 | 23,004,380 | 25,266 | 6,169 |
| BLAKE2s | integrated 953a81ec1 | 195,878 | 21,902,990 | 23,707 | 6,526 |
| BLAKE2s | b9d3ecdc0 | 190,690 | 21,261,310 | 22,683 | 6,526 |

The additional 5,188 steps saved versus integrated all come from the
inverse transform (127,446 → 122,258). Forward remains at 14,600.
Ten tests change. All 34 others, including the hint variants, retain
their prior counters. Both direct classes shrink by 14 Sierra and 102 CASM
words. The integrated compiler's increase in holes versus stock remains.
Threefold fewer steps is still out of reach on SHAKE from transforms alone.
Hash-to-point costs 187,061 even before any transform runs.

## Assurance and replay

[Loop.lean](Loop.lean) proves the bounded reduction constraints equivalent to
ordinary unsigned quotient and remainder for arbitrary witness values,
the exact mod-12289 output interval, and equality of finite loop executions
under a stable backedge hypothesis. The loop model permits arbitrary state
and early exits. It assumes enough gas and excludes observation of gas
changes. [Trace.rs](Trace.rs) matches Sierra invocations to CASM offsets
and reads division operands and witnesses from relocated VM memory.
[review.py](review.py) checks ordered equality for 5,120 reductions per
compiler across four signatures. Each direct run includes 512 forward,
512 intermediate and 512 final reductions. Each hint run includes 1,024
forward reductions. The candidate reaches checked bounded division on all
of these. The other compilers use dynamic u128 division on the inverse.

Lean also compares ten emitted candidate CASM windows with the expected
instruction strings. This includes the scalar tail, which has zero dynamic
iterations on 512 inputs. Sixty one-instruction mutations must disagree.
The offline checker rejects five mutated value pairs for every witness
against the modeled constraints. This checks recorded executions and
instruction shapes. The Rust matcher, VM, source mapping, instruction
semantics and cryptographic verifier remain trusted.

From the challenge root, use Lean 4.37.0 and Python 3. Replay fresh traces
against clean release builds of cairo-test using the [Falcon build
instructions](../falcon512/README.md). The project must live in a new
directory. P and J are the Perseverance and Jezero checkouts and S, I, N
are stock, integrated and candidate compiler trees. A clean local commit
of the patch on the exact integrated parent also works.

```sh
python3 -B rounds/falcon512/review.py rounds/falcon512/integrated
python3 -B rounds/falcon512/review.py rounds/falcon512/ntt
python3 -B rounds/nttloops/review.py
W=$(mktemp -d)
python3 -B rounds/falcon512/workload.py "$P" "$J" "$W/src" "$(scarb cache path)"
python3 -B rounds/nttloops/trace.py stock "$S" "$W/src/test" "$W/stock"
python3 -B rounds/nttloops/trace.py integrated "$I" "$W/src/test" "$W/integrated"
python3 -B rounds/nttloops/trace.py ntt "$N" "$W/src/test" "$W/ntt"
```

The candidate passed the compiler and lowering library suites (42 + 144),
Rust format checks and Clippy on both crates. The compiler regression
includes a changing backedge, unknown input and disabled target. Reverting
the patch restores the previous specialization policy and class identities.
